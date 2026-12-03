"""Double-entry General Ledger & Voucher Engine business logic."""

import hashlib
import math
import re
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import asc, desc, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.companies.models import Branch, Company, FinancialYear
from app.modules.companies.service import lock_financial_year
from app.modules.ledger.models import (
    JournalEntry,
    LedgerIdempotencyRecord,
    PostingBatch,
    Voucher,
    VoucherLine,
    VoucherNumberingSequence,
)
from app.modules.ledger.schemas import (
    TrialBalanceResponse,
    TrialBalanceRowResponse,
    VoucherCreateRequest,
    VoucherLineInput,
    VoucherUpdateRequest,
)
from app.modules.masters.models import CostCentre, Ledger, LedgerOpeningBalance
from app.modules.tenants.models import OrganizationSettings

VOUCHER_PREFIXES: dict[str, str] = {
    "JOURNAL": "JV",
    "CONTRA": "CTR",
    "PAYMENT": "PMT",
    "RECEIPT": "RCT",
    "SALES": "SLS",
    "PURCHASE": "PUR",
    "DEBIT_NOTE": "DBN",
    "CREDIT_NOTE": "CRN",
}


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _hash_request(payload_str: str) -> str:
    return hashlib.sha256(payload_str.encode("utf-8")).hexdigest()


def _fy_tag(fy: FinancialYear) -> str:
    years = re.findall(r"\d{4}", fy.label)
    if len(years) >= 2:
        return f"{years[0][-2:]}-{years[1][-2:]}"
    return f"{fy.start_date.strftime('%y')}-{fy.end_date.strftime('%y')}"


def _resolve_financial_year_for_voucher(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    financial_year_id: uuid.UUID | None,
    session_fy_id: uuid.UUID | None,
    posting_date: date,
) -> FinancialYear:
    target_fy_id = financial_year_id or session_fy_id
    if target_fy_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_fy_id,
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company.id,
            )
        )
        if fy is None:
            raise AppError(
                code="FINANCIAL_YEAR_NOT_FOUND",
                message="Financial year not found for this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return fy

    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == organization_id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= posting_date,
            FinancialYear.end_date >= posting_date,
        )
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message=f"No financial year found covering posting date {posting_date.isoformat()}.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    return fy


def _validate_dates_and_period(
    *,
    company: Company,
    fy: FinancialYear,
    voucher_date: date,
    posting_date: date,
) -> None:
    if fy.status != "OPEN":
        raise AppError(
            code="FINANCIAL_PERIOD_LOCKED",
            message=f"Cannot post or modify vouchers because financial year '{fy.label}' is {fy.status}.",
            status_code=status.HTTP_409_CONFLICT,
        )
    if posting_date < company.books_beginning_from:
        raise AppError(
            code="POSTING_BEFORE_BOOKS_BEGINNING",
            message=(
                f"Posting date {posting_date.isoformat()} cannot precede books beginning date "
                f"{company.books_beginning_from.isoformat()}."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if not (fy.start_date <= voucher_date <= fy.end_date):
        raise AppError(
            code="VOUCHER_DATE_OUT_OF_PERIOD",
            message=(
                f"Voucher date {voucher_date.isoformat()} falls outside {fy.label} "
                f"({fy.start_date.isoformat()} to {fy.end_date.isoformat()})."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if not (fy.start_date <= posting_date <= fy.end_date):
        raise AppError(
            code="POSTING_DATE_OUT_OF_PERIOD",
            message=(
                f"Posting date {posting_date.isoformat()} falls outside {fy.label} "
                f"({fy.start_date.isoformat()} to {fy.end_date.isoformat()})."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )


def _validate_type_specific_rules(
    *,
    voucher_type: str,
    resolved_lines: list[tuple[VoucherLineInput, Ledger]],
) -> None:
    """Enforce voucher-type double-entry classification rules."""
    debit_lines = [(line, ledger) for line, ledger in resolved_lines if line.debit_amount > Decimal("0")]
    credit_lines = [(line, ledger) for line, ledger in resolved_lines if line.credit_amount > Decimal("0")]

    if voucher_type == "CONTRA":
        invalid = [l.code for _, l in resolved_lines if l.ledger_type not in ("CASH", "BANK")]
        if invalid:
            raise AppError(
                code="CONTRA_REQUIRES_CASH_OR_BANK",
                message=f"Contra vouchers only allow CASH or BANK ledgers; invalid: {', '.join(invalid)}.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "PAYMENT":
        if not any(l.ledger_type in ("CASH", "BANK") for _, l in credit_lines):
            raise AppError(
                code="PAYMENT_REQUIRES_CASH_BANK_CREDIT",
                message="Payment vouchers require at least one CREDIT line on a CASH or BANK ledger.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "RECEIPT":
        if not any(l.ledger_type in ("CASH", "BANK") for _, l in debit_lines):
            raise AppError(
                code="RECEIPT_REQUIRES_CASH_BANK_DEBIT",
                message="Receipt vouchers require at least one DEBIT line on a CASH or BANK ledger.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "SALES":
        has_party_or_cash_dr = any(
            l.ledger_type in ("DEBTOR", "CASH", "BANK") for _, l in debit_lines
        )
        has_income_cr = any(
            l.account_group.classification == "INCOME" or l.ledger_type == "INCOME"
            for _, l in credit_lines
        )
        if not (has_party_or_cash_dr and has_income_cr):
            raise AppError(
                code="SALES_VOUCHER_RULE_VIOLATION",
                message=(
                    "Sales vouchers require at least one DEBIT on a DEBTOR/CASH/BANK ledger "
                    "and at least one CREDIT on an INCOME ledger."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "PURCHASE":
        has_party_or_cash_cr = any(
            l.ledger_type in ("CREDITOR", "CASH", "BANK") for _, l in credit_lines
        )
        has_expense_or_asset_dr = any(
            l.account_group.classification in ("EXPENSE", "ASSET")
            or l.ledger_type in ("EXPENSE", "ASSET", "TAX")
            for _, l in debit_lines
        )
        if not (has_party_or_cash_cr and has_expense_or_asset_dr):
            raise AppError(
                code="PURCHASE_VOUCHER_RULE_VIOLATION",
                message=(
                    "Purchase vouchers require at least one CREDIT on a CREDITOR/CASH/BANK ledger "
                    "and at least one DEBIT on an EXPENSE, ASSET, or TAX ledger."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "DEBIT_NOTE":
        if not any(l.ledger_type in ("CREDITOR", "DEBTOR") for _, l in debit_lines):
            raise AppError(
                code="DEBIT_NOTE_RULE_VIOLATION",
                message="Debit Note vouchers require at least one DEBIT line on a CREDITOR or DEBTOR ledger.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
    elif voucher_type == "CREDIT_NOTE":
        if not any(l.ledger_type in ("DEBTOR", "CREDITOR") for _, l in credit_lines):
            raise AppError(
                code="CREDIT_NOTE_RULE_VIOLATION",
                message="Credit Note vouchers require at least one CREDIT line on a DEBTOR or CREDITOR ledger.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )


@dataclass(slots=True)
class PreparedVoucherLines:
    """Validated lines and exact Decimal totals ready for persistence or posting."""

    lines: list[tuple[VoucherLineInput, Ledger, Decimal, Decimal]]
    total_debit: Decimal
    total_credit: Decimal
    base_total_debit: Decimal
    base_total_credit: Decimal
    is_balanced: bool


def _prepare_and_validate_lines(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company: Company,
    voucher_type: str,
    exchange_rate: Decimal,
    lines: list[VoucherLineInput],
    require_balanced: bool,
) -> PreparedVoucherLines:
    if len(lines) < 2:
        raise AppError(
            code="MIN_TWO_LINES_REQUIRED",
            message="At least two valid posting lines are required.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    ledger_ids = {l.ledger_id for l in lines}
    ledger_rows = list(
        db.scalars(
            select(Ledger)
            .options(joinedload(Ledger.account_group))
            .where(
                Ledger.id.in_(ledger_ids),
                Ledger.organization_id == organization_id,
                Ledger.company_id == company.id,
            )
        ).all()
    )
    ledgers_by_id = {l.id: l for l in ledger_rows}

    cost_centre_ids = {l.cost_centre_id for l in lines if l.cost_centre_id is not None}
    cost_centres_by_id: dict[uuid.UUID, CostCentre] = {}
    if cost_centre_ids:
        cc_rows = list(
            db.scalars(
                select(CostCentre).where(
                    CostCentre.id.in_(cost_centre_ids),
                    CostCentre.organization_id == organization_id,
                    CostCentre.company_id == company.id,
                )
            ).all()
        )
        cost_centres_by_id = {cc.id: cc for cc in cc_rows}

    resolved: list[tuple[VoucherLineInput, Ledger]] = []
    for line in lines:
        ledger = ledgers_by_id.get(line.ledger_id)
        if ledger is None:
            raise AppError(
                code="LEDGER_NOT_FOUND",
                message=f"Ledger '{line.ledger_id}' does not belong to the active company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if ledger.status != "ACTIVE" or not ledger.is_active:
            raise AppError(
                code="LEDGER_INACTIVE",
                message=f"Ledger '{ledger.code} - {ledger.name}' is {ledger.status} and cannot be posted.",
                status_code=status.HTTP_409_CONFLICT,
            )
        if line.cost_centre_id is not None:
            cc = cost_centres_by_id.get(line.cost_centre_id)
            if cc is None or not cc.is_active:
                raise AppError(
                    code="COST_CENTRE_INVALID",
                    message="Selected cost centre is invalid or inactive for this company.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
            if not ledger.allow_cost_centre:
                raise AppError(
                    code="COST_CENTRE_NOT_ALLOWED",
                    message=f"Ledger '{ledger.code}' is not configured for cost centre allocation.",
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        resolved.append((line, ledger))

    total_debit = Decimal("0.0000")
    total_credit = Decimal("0.0000")
    prepared_rows: list[tuple[VoucherLineInput, Ledger, Decimal, Decimal]] = []

    for line, ledger in resolved:
        dr = _q4(line.debit_amount)
        cr = _q4(line.credit_amount)
        if (dr > Decimal("0") and cr > Decimal("0")) or (dr == Decimal("0") and cr == Decimal("0")):
            raise AppError(
                code="INVALID_POSTING_LINE",
                message="Each posting line must carry either a positive debit or a positive credit.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        base_dr = _q4(dr * exchange_rate) if dr > Decimal("0") else Decimal("0.0000")
        base_cr = _q4(cr * exchange_rate) if cr > Decimal("0") else Decimal("0.0000")
        total_debit += dr
        total_credit += cr
        prepared_rows.append((line, ledger, base_dr, base_cr))

    is_balanced = total_debit == total_credit and total_debit > Decimal("0")
    if require_balanced:
        if not is_balanced:
            raise AppError(
                code="UNBALANCED_VOUCHER",
                message=(
                    f"Voucher debits ({total_debit}) must equal credits ({total_credit}) "
                    "and be strictly greater than zero."
                ),
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )
        _validate_type_specific_rules(voucher_type=voucher_type, resolved_lines=resolved)

    base_total_debit = sum((r[2] for r in prepared_rows), Decimal("0.0000"))
    base_total_credit = sum((r[3] for r in prepared_rows), Decimal("0.0000"))

    # Reconcile sub-unit FX rounding difference deterministically when tx currency is balanced
    if is_balanced and base_total_debit != base_total_credit:
        diff = base_total_debit - base_total_credit
        credit_indices = [idx for idx, r in enumerate(prepared_rows) if r[3] > Decimal("0")]
        if credit_indices and abs(diff) <= Decimal("0.0500"):
            max_idx = max(credit_indices, key=lambda idx: prepared_rows[idx][3])
            row_line, row_ledger, row_dr, row_cr = prepared_rows[max_idx]
            if row_cr + diff > Decimal("0"):
                prepared_rows[max_idx] = (row_line, row_ledger, row_dr, row_cr + diff)
                base_total_credit = sum((r[3] for r in prepared_rows), Decimal("0.0000"))

    if require_balanced and base_total_debit != base_total_credit:
        raise AppError(
            code="BASE_CURRENCY_IMBALANCE",
            message=(
                f"Base currency debits ({base_total_debit}) do not match credits "
                f"({base_total_credit})."
            ),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    return PreparedVoucherLines(
        lines=prepared_rows,
        total_debit=total_debit,
        total_credit=total_credit,
        base_total_debit=base_total_debit,
        base_total_credit=base_total_credit,
        is_balanced=is_balanced,
    )


def _allocate_voucher_number(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    fy: FinancialYear,
    voucher_type: str,
) -> str:
    """Allocate a gap-free sequential voucher number safe under concurrent transactions."""
    prefix = VOUCHER_PREFIXES[voucher_type]
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    if dialect_name == "postgresql":
        db.execute(
            pg_insert(VoucherNumberingSequence)
            .values(
                id=uuid.uuid4(),
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                voucher_type=voucher_type,
                prefix=prefix,
                next_number=1,
                padding=5,
                created_at=utcnow(),
                updated_at=utcnow(),
            )
            .on_conflict_do_nothing(
                index_elements=["company_id", "financial_year_id", "voucher_type"]
            )
        )
        seq = db.scalar(
            select(VoucherNumberingSequence)
            .where(
                VoucherNumberingSequence.company_id == company_id,
                VoucherNumberingSequence.financial_year_id == fy.id,
                VoucherNumberingSequence.voucher_type == voucher_type,
            )
            .with_for_update()
        )
    else:
        seq = db.scalar(
            select(VoucherNumberingSequence).where(
                VoucherNumberingSequence.company_id == company_id,
                VoucherNumberingSequence.financial_year_id == fy.id,
                VoucherNumberingSequence.voucher_type == voucher_type,
            )
        )
        if seq is None:
            seq = VoucherNumberingSequence(
                organization_id=organization_id,
                company_id=company_id,
                financial_year_id=fy.id,
                voucher_type=voucher_type,
                prefix=prefix,
                next_number=1,
                padding=5,
            )
            db.add(seq)
            db.flush()

    assert seq is not None
    assigned = seq.next_number
    seq.next_number = assigned + 1
    db.flush()
    return f"{seq.prefix}/{_fy_tag(fy)}/{assigned:0{seq.padding}d}"


def _load_voucher_full(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
) -> Voucher:
    voucher = db.scalar(
        select(Voucher)
        .options(
            joinedload(Voucher.lines),
            joinedload(Voucher.journal_entries),
        )
        .where(
            Voucher.id == voucher_id,
            Voucher.organization_id == organization_id,
            Voucher.company_id == company_id,
        )
        .execution_options(populate_existing=True)
    )
    if voucher is None:
        raise AppError(
            code="VOUCHER_NOT_FOUND",
            message="Voucher not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return voucher


def _validate_branch(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    branch_id: uuid.UUID | None,
) -> uuid.UUID | None:
    if branch_id is None:
        return None
    branch = db.scalar(
        select(Branch).where(
            Branch.id == branch_id,
            Branch.organization_id == organization_id,
            Branch.company_id == company_id,
            Branch.is_active.is_(True),
        )
    )
    if branch is None:
        raise AppError(
            code="BRANCH_NOT_FOUND",
            message="Selected branch does not exist or is inactive for this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return branch.id


def create_draft_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: VoucherCreateRequest,
    request_id: str | None,
    ip_address: str | None,
    auto_commit: bool = True,
) -> Voucher:
    """Create a DRAFT voucher with validated lines and period checks."""
    posting_date = payload.posting_date or payload.voucher_date
    branch_id = _validate_branch(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        branch_id=payload.branch_id,
    )
    fy = _resolve_financial_year_for_voucher(
        db,
        organization_id=ctx.organization.id,
        company=company,
        financial_year_id=payload.financial_year_id,
        session_fy_id=ctx.financial_year.id if ctx.financial_year else None,
        posting_date=posting_date,
    )
    _validate_dates_and_period(
        company=company,
        fy=fy,
        voucher_date=payload.voucher_date,
        posting_date=posting_date,
    )
    prepared = _prepare_and_validate_lines(
        db,
        organization_id=ctx.organization.id,
        company=company,
        voucher_type=payload.voucher_type,
        exchange_rate=payload.exchange_rate,
        lines=payload.lines,
        require_balanced=False,
    )

    voucher = Voucher(
        organization_id=ctx.organization.id,
        company_id=company.id,
        financial_year_id=fy.id,
        branch_id=branch_id,
        voucher_type=payload.voucher_type,
        voucher_number=None,
        status="DRAFT",
        voucher_date=payload.voucher_date,
        posting_date=posting_date,
        currency_code=payload.currency_code,
        exchange_rate=payload.exchange_rate,
        reference_number=payload.reference_number.strip() if payload.reference_number else None,
        reference_date=payload.reference_date,
        narration=payload.narration.strip() if payload.narration else None,
        total_debit=prepared.total_debit,
        total_credit=prepared.total_credit,
        is_balanced=prepared.is_balanced,
        created_by_user_id=ctx.user.id,
        version=1,
    )
    db.add(voucher)
    db.flush()

    for idx, (line_in, _ledger, base_dr, base_cr) in enumerate(prepared.lines, start=1):
        db.add(
            VoucherLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                voucher_id=voucher.id,
                line_number=idx,
                ledger_id=line_in.ledger_id,
                cost_centre_id=line_in.cost_centre_id,
                debit_amount=_q4(line_in.debit_amount),
                credit_amount=_q4(line_in.credit_amount),
                base_debit_amount=base_dr,
                base_credit_amount=base_cr,
                line_narration=line_in.line_narration.strip() if line_in.line_narration else None,
                party_reference=line_in.party_reference.strip() if line_in.party_reference else None,
            )
        )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="voucher.draft_created",
        entity_type="voucher",
        entity_id=str(voucher.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "voucher_type": voucher.voucher_type,
            "total_debit": str(voucher.total_debit),
            "total_credit": str(voucher.total_credit),
            "line_count": len(prepared.lines),
        },
    )
    if auto_commit:
        db.commit()
    else:
        db.flush()
    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher.id,
    )


def update_draft_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher_id: uuid.UUID,
    payload: VoucherUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> Voucher:
    """Edit an unposted voucher; strictly blocks edits once POSTED or REVERSED."""
    voucher = _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )
    if voucher.status in ("POSTED", "REVERSED"):
        raise AppError(
            code="VOUCHER_IMMUTABLE",
            message="Posted or reversed vouchers cannot be edited; use a controlled reversal.",
            status_code=status.HTTP_409_CONFLICT,
        )

    next_type = payload.voucher_type or voucher.voucher_type
    next_vdate = payload.voucher_date or voucher.voucher_date
    next_pdate = payload.posting_date or voucher.posting_date
    next_currency = payload.currency_code or voucher.currency_code
    next_rate = payload.exchange_rate or voucher.exchange_rate
    if payload.branch_id is not None:
        voucher.branch_id = _validate_branch(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            branch_id=payload.branch_id,
        )

    fy = db.get(FinancialYear, voucher.financial_year_id)
    assert fy is not None
    _validate_dates_and_period(
        company=company,
        fy=fy,
        voucher_date=next_vdate,
        posting_date=next_pdate,
    )

    line_inputs = (
        payload.lines
        if payload.lines is not None
        else [
            VoucherLineInput(
                ledger_id=l.ledger_id,
                cost_centre_id=l.cost_centre_id,
                debit_amount=l.debit_amount,
                credit_amount=l.credit_amount,
                line_narration=l.line_narration,
                party_reference=l.party_reference,
            )
            for l in voucher.lines
        ]
    )
    prepared = _prepare_and_validate_lines(
        db,
        organization_id=ctx.organization.id,
        company=company,
        voucher_type=next_type,
        exchange_rate=next_rate,
        lines=line_inputs,
        require_balanced=False,
    )

    voucher.voucher_type = next_type
    voucher.voucher_date = next_vdate
    voucher.posting_date = next_pdate
    voucher.currency_code = next_currency
    voucher.exchange_rate = next_rate
    if payload.reference_number is not None:
        voucher.reference_number = payload.reference_number.strip() or None
    if payload.reference_date is not None:
        voucher.reference_date = payload.reference_date
    if payload.narration is not None:
        voucher.narration = payload.narration.strip() or None

    voucher.total_debit = prepared.total_debit
    voucher.total_credit = prepared.total_credit
    voucher.is_balanced = prepared.is_balanced
    voucher.status = "DRAFT"
    voucher.validated_at = None
    voucher.validated_by_user_id = None
    voucher.approved_at = None
    voucher.approved_by_user_id = None
    voucher.version += 1

    voucher.lines.clear()
    db.flush()

    for idx, (line_in, _ledger, base_dr, base_cr) in enumerate(prepared.lines, start=1):
        voucher.lines.append(
            VoucherLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                voucher_id=voucher.id,
                line_number=idx,
                ledger_id=line_in.ledger_id,
                cost_centre_id=line_in.cost_centre_id,
                debit_amount=_q4(line_in.debit_amount),
                credit_amount=_q4(line_in.credit_amount),
                base_debit_amount=base_dr,
                base_credit_amount=base_cr,
                line_narration=line_in.line_narration.strip() if line_in.line_narration else None,
                party_reference=line_in.party_reference.strip() if line_in.party_reference else None,
            )
        )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="voucher.draft_updated",
        entity_type="voucher",
        entity_id=str(voucher.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"version": voucher.version, "total_debit": str(voucher.total_debit)},
    )
    db.commit()
    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher.id,
    )


def _validate_existing_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher: Voucher,
    financial_year: FinancialYear | None = None,
) -> PreparedVoucherLines:
    fy = financial_year or db.get(FinancialYear, voucher.financial_year_id)
    assert fy is not None
    _validate_dates_and_period(
        company=company,
        fy=fy,
        voucher_date=voucher.voucher_date,
        posting_date=voucher.posting_date,
    )
    line_inputs = [
        VoucherLineInput(
            ledger_id=l.ledger_id,
            cost_centre_id=l.cost_centre_id,
            debit_amount=l.debit_amount,
            credit_amount=l.credit_amount,
            line_narration=l.line_narration,
            party_reference=l.party_reference,
        )
        for l in voucher.lines
    ]
    return _prepare_and_validate_lines(
        db,
        organization_id=ctx.organization.id,
        company=company,
        voucher_type=voucher.voucher_type,
        exchange_rate=voucher.exchange_rate,
        lines=line_inputs,
        require_balanced=True,
    )


def validate_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> Voucher:
    """Validate all double-entry invariants and transition DRAFT -> VALIDATED."""
    voucher = _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )
    if voucher.status in ("POSTED", "REVERSED"):
        raise AppError(
            code="VOUCHER_IMMUTABLE",
            message="Posted or reversed vouchers cannot be re-validated.",
            status_code=status.HTTP_409_CONFLICT,
        )
    _validate_existing_voucher(db, ctx=ctx, company=company, voucher=voucher)
    voucher.status = "VALIDATED"
    voucher.validated_at = utcnow()
    voucher.validated_by_user_id = ctx.user.id
    voucher.version += 1

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="voucher.validated",
        entity_type="voucher",
        entity_id=str(voucher.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"voucher_type": voucher.voucher_type, "total_debit": str(voucher.total_debit)},
    )
    db.commit()
    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher.id,
    )


def approve_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> Voucher:
    """Validate and approve a voucher prior to GL posting."""
    voucher = _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )
    if voucher.status in ("POSTED", "REVERSED"):
        raise AppError(
            code="VOUCHER_IMMUTABLE",
            message="Posted or reversed vouchers cannot be approved again.",
            status_code=status.HTTP_409_CONFLICT,
        )
    _validate_existing_voucher(db, ctx=ctx, company=company, voucher=voucher)
    org_settings = db.scalar(
        select(OrganizationSettings).where(
            OrganizationSettings.organization_id == ctx.organization.id
        )
    )
    if (
        org_settings is not None
        and org_settings.require_maker_checker_vouchers
        and voucher.total_debit >= org_settings.maker_checker_threshold
        and voucher.created_by_user_id == ctx.user.id
    ):
        raise AppError(
            code="MAKER_CHECKER_VIOLATION",
            message="Maker-checker policy prohibits approving a voucher you created.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    now = utcnow()
    if voucher.validated_at is None:
        voucher.validated_at = now
        voucher.validated_by_user_id = ctx.user.id
    voucher.status = "APPROVED"
    voucher.approved_at = now
    voucher.approved_by_user_id = ctx.user.id
    voucher.version += 1

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="voucher.approved",
        entity_type="voucher",
        entity_id=str(voucher.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"voucher_type": voucher.voucher_type, "total_debit": str(voucher.total_debit)},
    )
    db.commit()
    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher.id,
    )


def post_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher_id: uuid.UUID,
    idempotency_key: str | None,
    request_id: str | None,
    ip_address: str | None,
    auto_commit: bool = True,
    enforce_maker_checker: bool | None = None,
) -> Voucher:
    """Atomically post a voucher into PostingBatch + immutable JournalEntry rows."""
    if idempotency_key:
        req_hash = _hash_request(f"VOUCHER_POST:{company.id}:{voucher_id}")
        existing_idem = db.scalar(
            select(LedgerIdempotencyRecord).where(
                LedgerIdempotencyRecord.company_id == company.id,
                LedgerIdempotencyRecord.operation == "VOUCHER_POST",
                LedgerIdempotencyRecord.idempotency_key == idempotency_key,
            )
        )
        if existing_idem is not None:
            if existing_idem.request_hash != req_hash:
                raise AppError(
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency key was already used for a different voucher posting request.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            return _load_voucher_full(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                voucher_id=existing_idem.voucher_id,
            )

    try:
        stmt = (
            select(Voucher)
            .options(selectinload(Voucher.lines))
            .where(
                Voucher.id == voucher_id,
                Voucher.organization_id == ctx.organization.id,
                Voucher.company_id == company.id,
            )
        )
        if db.bind is not None and db.bind.dialect.name == "postgresql":
            stmt = stmt.with_for_update().execution_options(populate_existing=True)

        voucher = db.scalar(stmt)
        if voucher is None:
            raise AppError(
                code="VOUCHER_NOT_FOUND",
                message="Voucher not found in this company.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if voucher.status in ("POSTED", "REVERSED"):
            raise AppError(
                code="VOUCHER_ALREADY_POSTED",
                message=f"Voucher is already {voucher.status} and cannot be posted twice.",
                status_code=status.HTTP_409_CONFLICT,
            )

        fy = lock_financial_year(
            db, company=company, financial_year_id=voucher.financial_year_id
        )
        prepared = _validate_existing_voucher(
            db, ctx=ctx, company=company, voucher=voucher, financial_year=fy
        )

        apply_maker_checker = auto_commit if enforce_maker_checker is None else enforce_maker_checker
        if apply_maker_checker:
            org_settings = db.scalar(
                select(OrganizationSettings).where(
                    OrganizationSettings.organization_id == ctx.organization.id
                )
            )
            if (
                org_settings is not None
                and org_settings.require_maker_checker_vouchers
                and voucher.total_debit >= org_settings.maker_checker_threshold
            ):
                if voucher.status != "APPROVED" or voucher.approved_by_user_id is None:
                    raise AppError(
                        code="APPROVAL_REQUIRED",
                        message="Maker-checker policy requires independent approval prior to posting.",
                        status_code=status.HTTP_409_CONFLICT,
                    )
                if voucher.approved_by_user_id == voucher.created_by_user_id:
                    raise AppError(
                        code="MAKER_CHECKER_VIOLATION",
                        message="Maker-checker policy requires an approver distinct from the voucher creator.",
                        status_code=status.HTTP_403_FORBIDDEN,
                    )

        voucher_number = _allocate_voucher_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            voucher_type=voucher.voucher_type,
        )
        now = utcnow()
        if voucher.validated_at is None:
            voucher.validated_at = now
            voucher.validated_by_user_id = ctx.user.id
        if voucher.approved_at is None:
            voucher.approved_at = now
            voucher.approved_by_user_id = ctx.user.id

        voucher.voucher_number = voucher_number
        voucher.status = "POSTED"
        voucher.posted_at = now
        voucher.posted_by_user_id = ctx.user.id
        voucher.total_debit = prepared.total_debit
        voucher.total_credit = prepared.total_credit
        voucher.is_balanced = True
        voucher.version += 1

        batch = PostingBatch(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            voucher_id=voucher.id,
            batch_number=f"PB-{voucher_number}",
            posting_date=voucher.posting_date,
            currency_code=voucher.currency_code,
            total_debit=prepared.total_debit,
            total_credit=prepared.total_credit,
            base_total_debit=prepared.base_total_debit,
            base_total_credit=prepared.base_total_credit,
            line_count=len(voucher.lines),
            posted_by_user_id=ctx.user.id,
            posted_at=now,
        )
        db.add(batch)
        db.flush()

        for vline, (_in, _ledger, base_dr, base_cr) in zip(voucher.lines, prepared.lines, strict=True):
            vline.base_debit_amount = base_dr
            vline.base_credit_amount = base_cr
            db.add(
                JournalEntry(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    posting_batch_id=batch.id,
                    voucher_id=voucher.id,
                    voucher_line_id=vline.id,
                    ledger_id=vline.ledger_id,
                    cost_centre_id=vline.cost_centre_id,
                    branch_id=voucher.branch_id,
                    entry_date=voucher.posting_date,
                    voucher_type=voucher.voucher_type,
                    voucher_number=voucher_number,
                    currency_code=voucher.currency_code,
                    debit_amount=vline.debit_amount,
                    credit_amount=vline.credit_amount,
                    base_debit_amount=base_dr,
                    base_credit_amount=base_cr,
                    is_reversal=voucher.is_reversal,
                    created_at=now,
                )
            )

        if idempotency_key:
            db.add(
                LedgerIdempotencyRecord(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    operation="VOUCHER_POST",
                    idempotency_key=idempotency_key,
                    request_hash=_hash_request(f"VOUCHER_POST:{company.id}:{voucher_id}"),
                    voucher_id=voucher.id,
                    response_status=200,
                    created_by_user_id=ctx.user.id,
                    created_at=now,
                )
            )

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="voucher.posted",
            entity_type="voucher",
            entity_id=str(voucher.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "voucher_number": voucher_number,
                "voucher_type": voucher.voucher_type,
                "posting_batch_id": str(batch.id),
                "total_debit": str(prepared.total_debit),
                "total_credit": str(prepared.total_credit),
                "base_total_debit": str(prepared.base_total_debit),
            },
        )
        if auto_commit:
            db.commit()
        else:
            db.flush()
    except Exception:
        db.rollback()
        raise

    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )


def reverse_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    voucher_id: uuid.UUID,
    reason: str,
    reversal_date: date | None,
    idempotency_key: str | None,
    request_id: str | None,
    ip_address: str | None,
    auto_commit: bool = True,
) -> Voucher:
    """Create a documented mirror reversal voucher and mark original voucher REVERSED."""
    clean_reason = reason.strip()
    if idempotency_key:
        req_hash = _hash_request(f"VOUCHER_REVERSE:{company.id}:{voucher_id}:{clean_reason}")
        existing_idem = db.scalar(
            select(LedgerIdempotencyRecord).where(
                LedgerIdempotencyRecord.company_id == company.id,
                LedgerIdempotencyRecord.operation == "VOUCHER_REVERSE",
                LedgerIdempotencyRecord.idempotency_key == idempotency_key,
            )
        )
        if existing_idem is not None:
            if existing_idem.request_hash != req_hash:
                raise AppError(
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency key was already used for a different reversal request.",
                    status_code=status.HTTP_409_CONFLICT,
                )
            return _load_voucher_full(
                db,
                organization_id=ctx.organization.id,
                company_id=company.id,
                voucher_id=existing_idem.voucher_id,
            )

    try:
        original = _load_voucher_full(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            voucher_id=voucher_id,
        )
        if original.status != "POSTED" or original.reversal_voucher_id is not None:
            raise AppError(
                code="VOUCHER_NOT_REVERSIBLE",
                message=f"Only POSTED vouchers without an existing reversal can be reversed (status: {original.status}).",
                status_code=status.HTTP_409_CONFLICT,
            )

        rev_date = reversal_date or original.posting_date
        fy = _resolve_financial_year_for_voucher(
            db,
            organization_id=ctx.organization.id,
            company=company,
            financial_year_id=None,
            session_fy_id=None,
            posting_date=rev_date,
        )
        fy = lock_financial_year(db, company=company, financial_year_id=fy.id)
        _validate_dates_and_period(
            company=company,
            fy=fy,
            voucher_date=rev_date,
            posting_date=rev_date,
        )

        rev_number = _allocate_voucher_number(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            fy=fy,
            voucher_type=original.voucher_type,
        )
        now = utcnow()
        reversal = Voucher(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            branch_id=original.branch_id,
            voucher_type=original.voucher_type,
            voucher_number=rev_number,
            status="POSTED",
            voucher_date=rev_date,
            posting_date=rev_date,
            currency_code=original.currency_code,
            exchange_rate=original.exchange_rate,
            reference_number=original.voucher_number,
            reference_date=original.posting_date,
            narration=f"Reversal of {original.voucher_number}: {clean_reason}",
            total_debit=original.total_credit,
            total_credit=original.total_debit,
            is_balanced=True,
            is_reversal=True,
            reversed_voucher_id=original.id,
            reversal_reason=clean_reason,
            validated_at=now,
            validated_by_user_id=ctx.user.id,
            approved_at=now,
            approved_by_user_id=ctx.user.id,
            posted_at=now,
            posted_by_user_id=ctx.user.id,
            created_by_user_id=ctx.user.id,
            version=1,
        )
        db.add(reversal)
        db.flush()

        base_total_debit = sum((l.base_credit_amount for l in original.lines), Decimal("0.0000"))
        base_total_credit = sum((l.base_debit_amount for l in original.lines), Decimal("0.0000"))

        batch = PostingBatch(
            organization_id=ctx.organization.id,
            company_id=company.id,
            financial_year_id=fy.id,
            voucher_id=reversal.id,
            batch_number=f"PB-{rev_number}",
            posting_date=rev_date,
            currency_code=reversal.currency_code,
            total_debit=reversal.total_debit,
            total_credit=reversal.total_credit,
            base_total_debit=base_total_debit,
            base_total_credit=base_total_credit,
            line_count=len(original.lines),
            posted_by_user_id=ctx.user.id,
            posted_at=now,
        )
        db.add(batch)
        db.flush()

        for idx, orig_line in enumerate(original.lines, start=1):
            rev_line = VoucherLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                voucher_id=reversal.id,
                line_number=idx,
                ledger_id=orig_line.ledger_id,
                cost_centre_id=orig_line.cost_centre_id,
                debit_amount=orig_line.credit_amount,
                credit_amount=orig_line.debit_amount,
                base_debit_amount=orig_line.base_credit_amount,
                base_credit_amount=orig_line.base_debit_amount,
                line_narration=f"Reversal: {orig_line.line_narration or ''}".strip(),
                party_reference=orig_line.party_reference,
            )
            db.add(rev_line)
            db.flush()
            db.add(
                JournalEntry(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    financial_year_id=fy.id,
                    posting_batch_id=batch.id,
                    voucher_id=reversal.id,
                    voucher_line_id=rev_line.id,
                    ledger_id=rev_line.ledger_id,
                    cost_centre_id=rev_line.cost_centre_id,
                    branch_id=reversal.branch_id,
                    entry_date=rev_date,
                    voucher_type=reversal.voucher_type,
                    voucher_number=rev_number,
                    currency_code=reversal.currency_code,
                    debit_amount=rev_line.debit_amount,
                    credit_amount=rev_line.credit_amount,
                    base_debit_amount=rev_line.base_debit_amount,
                    base_credit_amount=rev_line.base_credit_amount,
                    is_reversal=True,
                    created_at=now,
                )
            )

        original.status = "REVERSED"
        original.reversed_at = now
        original.reversed_by_user_id = ctx.user.id
        original.reversal_voucher_id = reversal.id
        original.reversal_reason = clean_reason
        original.version += 1

        if idempotency_key:
            db.add(
                LedgerIdempotencyRecord(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    operation="VOUCHER_REVERSE",
                    idempotency_key=idempotency_key,
                    request_hash=_hash_request(f"VOUCHER_REVERSE:{company.id}:{voucher_id}:{clean_reason}"),
                    voucher_id=reversal.id,
                    response_status=200,
                    created_by_user_id=ctx.user.id,
                    created_at=now,
                )
            )

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="voucher.reversed",
            entity_type="voucher",
            entity_id=str(original.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "original_number": original.voucher_number,
                "reversal_voucher_id": str(reversal.id),
                "reversal_number": rev_number,
                "reason": clean_reason,
            },
        )
        if auto_commit:
            db.commit()
        else:
            db.flush()
    except Exception:
        db.rollback()
        raise

    return _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=reversal.id,
    )


def list_vouchers(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    search: str | None = None,
    voucher_type: str | None = None,
    voucher_status: str | None = None,
    financial_year_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 25,
) -> tuple[list[Voucher], int, int]:
    """List company vouchers with filters and pagination."""
    filters = [
        Voucher.organization_id == ctx.organization.id,
        Voucher.company_id == company.id,
    ]
    if financial_year_id is not None:
        filters.append(Voucher.financial_year_id == financial_year_id)
    if voucher_type:
        filters.append(Voucher.voucher_type == voucher_type.upper())
    if voucher_status:
        filters.append(Voucher.status == voucher_status.upper())
    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(func.coalesce(Voucher.voucher_number, "")).like(term),
                func.lower(func.coalesce(Voucher.reference_number, "")).like(term),
                func.lower(func.coalesce(Voucher.narration, "")).like(term),
            )
        )

    total = int(db.scalar(select(func.count(Voucher.id)).where(*filters)) or 0)
    rows = list(
        db.scalars(
            select(Voucher)
            .options(joinedload(Voucher.lines), joinedload(Voucher.journal_entries))
            .where(*filters)
            .order_by(desc(Voucher.posting_date), desc(Voucher.created_at))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .unique()
        .all()
    )
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return rows, total, total_pages


def compute_trial_balance(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    financial_year_id: uuid.UUID | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_id: uuid.UUID | None = None,
    cost_centre_id: uuid.UUID | None = None,
    sort_by: str = "code",
    sort_order: str = "asc",
) -> TrialBalanceResponse:
    """Compute live Trial Balance from opening balances and posted JournalEntry rows."""
    target_fy_id = financial_year_id or (ctx.financial_year.id if ctx.financial_year else None)
    if target_fy_id is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == target_fy_id,
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
        )
    else:
        fy = db.scalar(
            select(FinancialYear)
            .where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
            .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
        )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="No financial year available for Trial Balance.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    eff_from = from_date or fy.start_date
    eff_to = to_date or fy.end_date

    ledgers = list(
        db.scalars(
            select(Ledger)
            .options(joinedload(Ledger.account_group))
            .where(
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
            )
            .order_by(asc(Ledger.code))
        ).all()
    )

    obs_by_ledger = (
        {
            ob.ledger_id: ob
            for ob in db.scalars(
                select(LedgerOpeningBalance).where(
                    LedgerOpeningBalance.organization_id == ctx.organization.id,
                    LedgerOpeningBalance.company_id == company.id,
                    LedgerOpeningBalance.financial_year_id == fy.id,
                )
            ).all()
        }
        if branch_id is None and cost_centre_id is None
        else {}
    )

    je_base_filters = [
        JournalEntry.organization_id == ctx.organization.id,
        JournalEntry.company_id == company.id,
        JournalEntry.financial_year_id == fy.id,
    ]
    if branch_id is not None:
        je_base_filters.append(JournalEntry.branch_id == branch_id)
    if cost_centre_id is not None:
        je_base_filters.append(JournalEntry.cost_centre_id == cost_centre_id)

    pre_net: dict[uuid.UUID, Decimal] = {}
    if eff_from > fy.start_date:
        for row in db.execute(
            select(
                JournalEntry.ledger_id,
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            )
            .where(
                *je_base_filters,
                JournalEntry.entry_date >= fy.start_date,
                JournalEntry.entry_date < eff_from,
            )
            .group_by(JournalEntry.ledger_id)
        ).all():
            pre_net[row[0]] = _q4(Decimal(str(row[1]))) - _q4(Decimal(str(row[2])))

    je_totals = {
        row[0]: (
            Decimal(str(row[1])).quantize(Decimal("0.0001")),
            Decimal(str(row[2])).quantize(Decimal("0.0001")),
        )
        for row in db.execute(
            select(
                JournalEntry.ledger_id,
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            )
            .where(
                *je_base_filters,
                JournalEntry.entry_date >= eff_from,
                JournalEntry.entry_date <= eff_to,
            )
            .group_by(JournalEntry.ledger_id)
        ).all()
    }

    rows: list[TrialBalanceRowResponse] = []
    tot_open_dr = Decimal("0.0000")
    tot_open_cr = Decimal("0.0000")
    tot_per_dr = Decimal("0.0000")
    tot_per_cr = Decimal("0.0000")
    tot_close_dr = Decimal("0.0000")
    tot_close_cr = Decimal("0.0000")

    for ledger in ledgers:
        ob = obs_by_ledger.get(ledger.id)
        ob_signed = (
            (ob.amount if ob.direction == "DEBIT" else -ob.amount)
            if ob is not None
            else Decimal("0.0000")
        )
        open_signed = ob_signed + pre_net.get(ledger.id, Decimal("0.0000"))
        open_dr = open_signed if open_signed > Decimal("0") else Decimal("0.0000")
        open_cr = abs(open_signed) if open_signed < Decimal("0") else Decimal("0.0000")
        per_dr, per_cr = je_totals.get(ledger.id, (Decimal("0.0000"), Decimal("0.0000")))

        if (
            open_dr == Decimal("0")
            and open_cr == Decimal("0")
            and per_dr == Decimal("0")
            and per_cr == Decimal("0")
        ):
            continue

        net = (open_dr + per_dr) - (open_cr + per_cr)
        close_dr = net if net > Decimal("0") else Decimal("0.0000")
        close_cr = abs(net) if net < Decimal("0") else Decimal("0.0000")

        tot_open_dr += open_dr
        tot_open_cr += open_cr
        tot_per_dr += per_dr
        tot_per_cr += per_cr
        tot_close_dr += close_dr
        tot_close_cr += close_cr

        rows.append(
            TrialBalanceRowResponse(
                ledger_id=ledger.id,
                ledger_code=ledger.code,
                ledger_name=ledger.name,
                account_group_name=ledger.account_group.name,
                classification=ledger.account_group.classification,
                opening_debit=str(open_dr),
                opening_credit=str(open_cr),
                period_debit=str(per_dr),
                period_credit=str(per_cr),
                closing_debit=str(close_dr),
                closing_credit=str(close_cr),
            )
        )

    reverse = sort_order.lower() == "desc"
    if sort_by == "name":
        rows.sort(key=lambda r: r.ledger_name.lower(), reverse=reverse)
    elif sort_by == "closing_debit":
        rows.sort(key=lambda r: Decimal(r.closing_debit), reverse=reverse)
    elif sort_by == "closing_credit":
        rows.sort(key=lambda r: Decimal(r.closing_credit), reverse=reverse)
    else:
        rows.sort(key=lambda r: r.ledger_code, reverse=reverse)

    return TrialBalanceResponse(
        company_id=company.id,
        financial_year_id=fy.id,
        financial_year_label=fy.label,
        currency_code=company.base_currency,
        rows=rows,
        total_opening_debit=str(tot_open_dr),
        total_opening_credit=str(tot_open_cr),
        total_period_debit=str(tot_per_dr),
        total_period_credit=str(tot_per_cr),
        total_closing_debit=str(tot_close_dr),
        total_closing_credit=str(tot_close_cr),
        is_balanced=(tot_close_dr == tot_close_cr and tot_per_dr == tot_per_cr),
    )
