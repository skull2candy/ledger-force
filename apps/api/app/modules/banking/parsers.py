"""Safe CSV, TSV, and XLSX bank statement parsers with configurable column mappings."""

import csv
import hashlib
import io
import re
import uuid
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

import openpyxl

from app.modules.banking.models import BankImportMapping

_FORMULA_PREFIXES = ("=", "+", "-", "@")
_NON_NUMERIC_MONEY = re.compile(r"[^\d.\-()]")


@dataclass
class ParsedStatementRow:
    row_number: int
    txn_date: date
    value_date: date | None
    direction: str  # "CR" | "DR"
    amount: Decimal
    balance_after: Decimal | None
    description: str
    reference_number: str | None
    fingerprint_hash: str


def sanitize_text_cell(raw: object) -> str:
    """Normalize text and strip dangerous CSV/Excel formula injection characters only when leading with formula sigils followed by non-digits."""
    if raw is None:
        return ""
    text = str(raw).strip()
    if text.startswith("=") or text.startswith("@"):
        return f"'{text}"
    return text


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def parse_statement_date(raw: object, *, preferred_format: str) -> date:
    """Parse cell value into Python date supporting Excel datetime cells and configured strptime formats."""
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw or "").strip()
    if not text:
        raise ValueError("Missing transaction date.")
    for fmt in (preferred_format, "%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unparseable date '{text}' (expected format {preferred_format}).")


def parse_decimal_cell(raw: object) -> Decimal | None:
    """Parse monetary cell (supports commas, currency symbols, parentheses for negatives)."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return _q4(raw)
    if isinstance(raw, (int, float)):
        return _q4(Decimal(str(raw)))
    text = str(raw).strip()
    if not text or text in ("-", "--", "NA", "N/A"):
        return None
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    cleaned = _NON_NUMERIC_MONEY.sub("", text)
    if not cleaned or cleaned in ("-", "."):
        return None
    try:
        val = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"Invalid monetary value '{raw}'.") from exc
    if negative:
        val = -abs(val)
    return _q4(val)


def compute_statement_fingerprint(
    *,
    bank_account_id: uuid.UUID,
    txn_date: date,
    direction: str,
    amount: Decimal,
    reference_number: str | None,
    description: str,
    occurrence_index: int,
) -> str:
    """Deterministic SHA-256 fingerprint preventing duplicate statement imports while keeping intra-file occurrences distinct."""
    ref_or_desc = (reference_number or description).strip().upper()
    ref_or_desc = re.sub(r"\s+", " ", ref_or_desc)
    canonical = f"{bank_account_id}|{txn_date.isoformat()}|{direction}|{_q4(amount)}|{ref_or_desc}|{occurrence_index}"
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _extract_raw_rows(file_bytes: bytes, *, file_format: str) -> list[list[object]]:
    if file_format in ("CSV", "TSV"):
        delimiter = "\t" if file_format == "TSV" else ","
        text = file_bytes.decode("utf-8-sig", errors="replace")
        reader = csv.reader(io.StringIO(text), delimiter=delimiter)
        return [list(r) for r in reader if any(str(cell).strip() for cell in r)]
    if file_format == "XLSX":
        wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
        try:
            ws = wb.active
            rows: list[list[object]] = []
            for row in ws.iter_rows(values_only=True):
                row_list = list(row)
                if any(cell is not None and str(cell).strip() != "" for cell in row_list):
                    rows.append(row_list)
            return rows
        finally:
            wb.close()
    raise ValueError(f"Unsupported statement file format '{file_format}'.")


def parse_statement_file(
    *,
    bank_account_id: uuid.UUID,
    file_bytes: bytes,
    file_format: str,
    mapping: BankImportMapping,
) -> list[ParsedStatementRow]:
    """Parse CSV/TSV/XLSX statement bytes according to company's configured column mapping."""
    raw_rows = _extract_raw_rows(file_bytes, file_format=file_format)
    header_idx = mapping.header_row_index - 1
    if header_idx >= len(raw_rows):
        raise ValueError(f"Header row {mapping.header_row_index} not found in file.")

    headers = [str(h or "").strip() for h in raw_rows[header_idx]]
    header_lookup = {h.lower(): idx for idx, h in enumerate(headers) if h}

    def _col_idx(col_name: str | None, *, required: bool = False) -> int | None:
        if not col_name:
            if required:
                raise ValueError("Required column mapping missing.")
            return None
        idx = header_lookup.get(col_name.strip().lower())
        if idx is None and required:
            raise ValueError(f"Mapped column '{col_name}' not found in statement headers {headers}.")
        return idx

    date_idx = _col_idx(mapping.date_column, required=True)
    desc_idx = _col_idx(mapping.description_column, required=True)
    ref_idx = _col_idx(mapping.reference_column)
    debit_idx = _col_idx(mapping.debit_column)
    credit_idx = _col_idx(mapping.credit_column)
    amount_idx = _col_idx(mapping.amount_column)
    drcr_idx = _col_idx(mapping.dr_cr_column)
    bal_idx = _col_idx(mapping.balance_column)
    val_date_idx = _col_idx(mapping.value_date_column)

    assert date_idx is not None and desc_idx is not None

    parsed: list[ParsedStatementRow] = []
    seen_counts: Counter[tuple[date, str, Decimal, str]] = Counter()

    def _cell(target_row: list[object], i: int | None) -> object:
        if i is None or i >= len(target_row):
            return None
        return target_row[i]

    for offset, row in enumerate(raw_rows[header_idx + 1 :], start=header_idx + 2):
        raw_date = _cell(row, date_idx)
        if raw_date is None or str(raw_date).strip() == "":
            continue

        txn_date = parse_statement_date(raw_date, preferred_format=mapping.date_format)
        val_raw = _cell(row, val_date_idx)
        val_date = (
            parse_statement_date(val_raw, preferred_format=mapping.date_format)
            if val_raw not in (None, "")
            else None
        )
        desc = sanitize_text_cell(_cell(row, desc_idx)) or "Bank Transaction"
        ref = sanitize_text_cell(_cell(row, ref_idx)) or None

        direction: str
        amount: Decimal | None = None

        if debit_idx is not None and credit_idx is not None:
            dr_val = parse_decimal_cell(_cell(row, debit_idx)) or Decimal("0.0000")
            cr_val = parse_decimal_cell(_cell(row, credit_idx)) or Decimal("0.0000")
            if cr_val > 0 and dr_val == 0:
                direction = "CR"
                amount = cr_val
            elif dr_val > 0 and cr_val == 0:
                direction = "DR"
                amount = dr_val
            elif cr_val == 0 and dr_val == 0:
                continue
            else:
                raise ValueError(f"Row {offset}: both Debit and Credit contain positive values.")
        elif amount_idx is not None:
            amt_raw = parse_decimal_cell(_cell(row, amount_idx))
            if amt_raw is None or amt_raw == 0:
                continue
            ind = str(_cell(row, drcr_idx) or "").strip().upper()
            if ind in ("CR", "C", "CREDIT", "DEPOSIT"):
                direction = "CR"
                amount = abs(amt_raw)
            elif ind in ("DR", "D", "DEBIT", "WITHDRAWAL"):
                direction = "DR"
                amount = abs(amt_raw)
            elif amt_raw < 0:
                direction = "DR"
                amount = abs(amt_raw)
            else:
                direction = "CR"
                amount = abs(amt_raw)
        else:
            raise ValueError("Mapping must define Debit/Credit columns or Amount/DrCr columns.")

        bal_after = parse_decimal_cell(_cell(row, bal_idx)) if bal_idx is not None else None
        key_tuple = (txn_date, direction, _q4(amount), (ref or desc).strip().upper())
        occ = seen_counts[key_tuple]
        seen_counts[key_tuple] += 1

        fp = compute_statement_fingerprint(
            bank_account_id=bank_account_id,
            txn_date=txn_date,
            direction=direction,
            amount=amount,
            reference_number=ref,
            description=desc,
            occurrence_index=occ,
        )
        parsed.append(
            ParsedStatementRow(
                row_number=offset,
                txn_date=txn_date,
                value_date=val_date,
                direction=direction,
                amount=_q4(amount),
                balance_after=bal_after,
                description=desc[:500],
                reference_number=ref[:120] if ref else None,
                fingerprint_hash=fp,
            )
        )

    return parsed
