"""Banking Masters, Cheque Books, Statement Imports, Reconciliation & Cash Flow services."""

import hashlib
import uuid
from collections import defaultdict
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from fastapi import status
from sqlalchemy import asc, desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.audit import record_audit_event
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.modules.banking.crypto import (
    blind_index_hmac,
    decrypt_sensitive_field,
    encrypt_sensitive_field,
    mask_account_number,
)
from app.modules.banking.models import (
    BankAccount,
    BankImportMapping,
    BankPaymentInstrument,
    BankReconciliationMatch,
    BankStatementImport,
    BankStatementLine,
    ChequeBook,
    ChequeLeaf,
)
from app.modules.banking.parsers import parse_statement_file
from app.modules.banking.schemas import (
    BankAccountCreateRequest,
    BankAccountResponse,
    BankBookTransactionRow,
    BankImportMappingCreateRequest,
    BankingVoucherCreateRequest,
    BankReconciliationStatementResponse,
    BankStatementLineResponse,
    CashFlowAnalysisResponse,
    ChequeBookCreateRequest,
    ChequeBookResponse,
    ChequeStatusUpdateRequest,
    ExplicitAuthorizedPostRequest,
    LiquidityAccountRow,
    MarkExceptionRequest,
    MatchCandidateSuggestion,
    ReconcileManyToOneRequest,
    ReconcileStatementRequest,
    UnmatchRequest,
)
from app.modules.companies.models import Company, FinancialYear
from app.modules.ledger.models import JournalEntry, Voucher
from app.modules.ledger.schemas import VoucherCreateRequest, VoucherLineInput
from app.modules.ledger.service import create_draft_voucher, post_voucher
from app.modules.masters.models import Ledger, LedgerOpeningBalance


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _compute_ledger_balance_as_of(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    ledger_id: uuid.UUID,
    as_of_date: date | None = None,
    fy_id: uuid.UUID | None = None,
) -> Decimal:
    """Compute signed book balance (Debit positive, Credit negative) for a Bank/Cash ledger."""
    fy: FinancialYear | None = None
    if fy_id is not None:
        fy = db.get(FinancialYear, fy_id)
    elif as_of_date is not None:
        fy = db.scalar(
            select(FinancialYear).where(
                FinancialYear.organization_id == organization_id,
                FinancialYear.company_id == company_id,
                FinancialYear.start_date <= as_of_date,
                FinancialYear.end_date >= as_of_date,
            )
        )
    if fy is None:
        fy = db.scalar(
            select(FinancialYear)
            .where(FinancialYear.organization_id == organization_id, FinancialYear.company_id == company_id)
            .order_by(desc(FinancialYear.is_default), desc(FinancialYear.start_date))
        )

    bal = Decimal("0.0000")
    je_filters = [
        JournalEntry.organization_id == organization_id,
        JournalEntry.company_id == company_id,
        JournalEntry.ledger_id == ledger_id,
    ]
    if fy is not None:
        ob = db.scalar(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.financial_year_id == fy.id,
                LedgerOpeningBalance.ledger_id == ledger_id,
            )
        )
        if ob is not None:
            amt = _q4(Decimal(ob.amount))
            bal += amt if ob.direction == "DEBIT" else -amt
        je_filters.append(JournalEntry.financial_year_id == fy.id)
    if as_of_date is not None:
        je_filters.append(JournalEntry.entry_date <= as_of_date)

    row = db.execute(
        select(
            func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
            func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
        ).where(*je_filters)
    ).one()
    bal += _q4(Decimal(str(row[0]))) - _q4(Decimal(str(row[1])))
    return _q4(bal)


def serialize_bank_account(
    db: Session, *, ctx: TenantContext, company: Company, acct: BankAccount
) -> BankAccountResponse:
    bal = _compute_ledger_balance_as_of(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=acct.ledger_id,
        fy_id=ctx.financial_year.id if ctx.financial_year else None,
    )
    return BankAccountResponse(
        id=acct.id,
        company_id=acct.company_id,
        ledger_id=acct.ledger_id,
        ledger_code=acct.ledger.code,
        ledger_name=acct.ledger.name,
        account_name=acct.account_name,
        bank_name=acct.bank_name,
        branch_name=acct.branch_name,
        account_type=acct.account_type,  # type: ignore[arg-type]
        account_number_masked=acct.account_number_masked,
        ifsc_code=acct.ifsc_code,
        swift_code=acct.swift_code,
        currency_code=acct.currency_code,
        overdraft_limit=str(acct.overdraft_limit),
        default_import_mapping_id=acct.default_import_mapping_id,
        book_balance=str(bal),
        is_active=acct.is_active,
    )


def serialize_statement_line(line: BankStatementLine) -> BankStatementLineResponse:
    rem = _q4(line.amount - line.reconciled_amount)
    return BankStatementLineResponse(
        id=line.id,
        import_id=line.import_id,
        bank_account_id=line.bank_account_id,
        row_number=line.row_number,
        txn_date=line.txn_date,
        value_date=line.value_date,
        direction=line.direction,  # type: ignore[arg-type]
        amount=str(line.amount),
        balance_after=str(line.balance_after) if line.balance_after is not None else None,
        description=line.description,
        reference_number=line.reference_number,
        is_duplicate=line.is_duplicate,
        reconciled_amount=str(line.reconciled_amount),
        remaining_amount=str(rem),
        match_status=line.match_status,  # type: ignore[arg-type]
        exception_reason=line.exception_reason,
        variance_amount=str(line.variance_amount),
        reconciled_at=line.reconciled_at,
    )


def create_import_mapping(
    db: Session, *, ctx: TenantContext, company: Company, payload: BankImportMappingCreateRequest
) -> BankImportMapping:
    dup = db.scalar(
        select(BankImportMapping).where(
            BankImportMapping.company_id == company.id,
            BankImportMapping.mapping_name == payload.mapping_name.strip(),
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_IMPORT_MAPPING",
            message=f"Import mapping '{payload.mapping_name}' already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )
    mapping = BankImportMapping(
        organization_id=ctx.organization.id,
        company_id=company.id,
        mapping_name=payload.mapping_name.strip(),
        file_format=payload.file_format,
        header_row_index=payload.header_row_index,
        date_column=payload.date_column.strip(),
        date_format=payload.date_format.strip(),
        description_column=payload.description_column.strip(),
        reference_column=payload.reference_column.strip() if payload.reference_column else None,
        debit_column=payload.debit_column.strip() if payload.debit_column else None,
        credit_column=payload.credit_column.strip() if payload.credit_column else None,
        amount_column=payload.amount_column.strip() if payload.amount_column else None,
        dr_cr_column=payload.dr_cr_column.strip() if payload.dr_cr_column else None,
        balance_column=payload.balance_column.strip() if payload.balance_column else None,
        value_date_column=payload.value_date_column.strip() if payload.value_date_column else None,
    )
    db.add(mapping)
    db.commit()
    db.refresh(mapping)
    return mapping


def get_authorized_bank_account(
    db: Session, *, ctx: TenantContext, company: Company, bank_account_id: uuid.UUID
) -> BankAccount:
    acct = db.scalar(
        select(BankAccount)
        .options(joinedload(BankAccount.ledger))
        .where(
            BankAccount.id == bank_account_id,
            BankAccount.organization_id == ctx.organization.id,
            BankAccount.company_id == company.id,
        )
    )
    if acct is None:
        raise AppError(
            code="BANK_ACCOUNT_NOT_FOUND",
            message="Bank account not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return acct


def create_bank_account(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: BankAccountCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> BankAccount:
    ledger = db.scalar(
        select(Ledger).where(
            Ledger.id == payload.ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
            Ledger.status == "ACTIVE",
        )
    )
    if ledger is None or ledger.ledger_type != "BANK":
        raise AppError(
            code="INVALID_BANK_LEDGER",
            message="Selected accounting ledger must be an ACTIVE ledger of type 'BANK'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )

    acct_hash = blind_index_hmac(payload.account_number)
    dup = db.scalar(
        select(BankAccount).where(
            BankAccount.company_id == company.id, BankAccount.account_number_hash == acct_hash
        )
    )
    if dup is not None:
        raise AppError(
            code="DUPLICATE_BANK_ACCOUNT",
            message="A bank account with this account number already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if payload.default_import_mapping_id is not None:
        m = db.scalar(
            select(BankImportMapping).where(
                BankImportMapping.id == payload.default_import_mapping_id,
                BankImportMapping.company_id == company.id,
            )
        )
        if m is None:
            raise AppError(code="IMPORT_MAPPING_NOT_FOUND", message="Default import mapping not found.", status_code=404)

    acct = BankAccount(
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=ledger.id,
        account_name=payload.account_name.strip(),
        bank_name=payload.bank_name.strip(),
        branch_name=payload.branch_name.strip() if payload.branch_name else None,
        account_type=payload.account_type,
        account_number_encrypted=encrypt_sensitive_field(payload.account_number),
        account_number_masked=mask_account_number(payload.account_number),
        account_number_hash=acct_hash,
        ifsc_code=payload.ifsc_code,
        swift_code=payload.swift_code.strip().upper() if payload.swift_code else None,
        currency_code=payload.currency_code,
        overdraft_limit=_q4(payload.overdraft_limit),
        default_import_mapping_id=payload.default_import_mapping_id,
    )
    db.add(acct)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.account.created",
        entity_type="bank_account",
        entity_id=str(acct.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"masked": acct.account_number_masked, "bank_name": acct.bank_name},
    )
    db.commit()
    return get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=acct.id)


def reveal_bank_account_number(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    bank_account_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> tuple[BankAccount, str]:
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    plaintext = decrypt_sensitive_field(acct.account_number_encrypted)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.account.sensitive_revealed",
        entity_type="bank_account",
        entity_id=str(acct.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"masked": acct.account_number_masked},
    )
    db.commit()
    return acct, plaintext


def create_cheque_book(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    bank_account_id: uuid.UUID,
    payload: ChequeBookCreateRequest,
) -> ChequeBookResponse:
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    prefix = payload.series_prefix.strip().upper()
    leaf_numbers = [f"{prefix}{n:0{payload.padding}d}" for n in range(payload.start_number, payload.end_number + 1)]

    existing = db.scalars(
        select(ChequeLeaf.cheque_number).where(
            ChequeLeaf.bank_account_id == acct.id,
            ChequeLeaf.cheque_number.in_(leaf_numbers),
        )
    ).all()
    if existing:
        raise AppError(
            code="DUPLICATE_CHEQUE_RANGE",
            message=f"Cheque number(s) already registered for this account (e.g. {existing[0]}).",
            status_code=status.HTTP_409_CONFLICT,
        )

    book = ChequeBook(
        organization_id=ctx.organization.id,
        company_id=company.id,
        bank_account_id=acct.id,
        book_name=payload.book_name.strip(),
        series_prefix=prefix,
        start_number=payload.start_number,
        end_number=payload.end_number,
        next_number=payload.start_number,
        padding=payload.padding,
    )
    db.add(book)
    db.flush()

    leaves = [
        ChequeLeaf(
            organization_id=ctx.organization.id,
            company_id=company.id,
            bank_account_id=acct.id,
            cheque_book_id=book.id,
            cheque_number=num_str,
            status="AVAILABLE",
        )
        for num_str in leaf_numbers
    ]
    db.add_all(leaves)
    db.commit()
    return serialize_cheque_book(db, book=book)


def serialize_cheque_book(db: Session, *, book: ChequeBook) -> ChequeBookResponse:
    counts = dict(
        db.execute(
            select(ChequeLeaf.status, func.count(ChequeLeaf.id))
            .where(ChequeLeaf.cheque_book_id == book.id)
            .group_by(ChequeLeaf.status)
        ).all()
    )
    return ChequeBookResponse(
        id=book.id,
        bank_account_id=book.bank_account_id,
        book_name=book.book_name,
        series_prefix=book.series_prefix,
        start_number=book.start_number,
        end_number=book.end_number,
        next_number=book.next_number,
        padding=book.padding,
        available_count=int(counts.get("AVAILABLE", 0)),
        issued_count=int(counts.get("ISSUED", 0)),
        cleared_count=int(counts.get("CLEARED", 0)),
        is_active=book.is_active,
    )


def update_cheque_leaf_status(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    leaf_id: uuid.UUID,
    payload: ChequeStatusUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> ChequeLeaf:
    leaf = db.scalar(
        select(ChequeLeaf).where(
            ChequeLeaf.id == leaf_id,
            ChequeLeaf.organization_id == ctx.organization.id,
            ChequeLeaf.company_id == company.id,
        )
    )
    if leaf is None:
        raise AppError(code="CHEQUE_LEAF_NOT_FOUND", message="Cheque leaf not found.", status_code=404)
    if leaf.status == "CLEARED" and payload.status in ("CANCELLED", "VOID"):
        raise AppError(
            code="CHEQUE_ALREADY_CLEARED",
            message="Cleared cheque cannot be cancelled or voided; reverse or unmatch reconciliation first.",
            status_code=409,
        )

    leaf.status = payload.status
    leaf.remarks = payload.remarks
    instr = db.scalar(
        select(BankPaymentInstrument).where(BankPaymentInstrument.cheque_leaf_id == leaf.id)
    )
    if instr is not None and payload.status in ("BOUNCED", "CANCELLED"):
        instr.clearance_status = payload.status

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.cheque.status_updated",
        entity_type="cheque_leaf",
        entity_id=str(leaf.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"cheque_number": leaf.cheque_number, "status": payload.status},
    )
    db.commit()
    db.refresh(leaf)
    return leaf


def create_cash_or_bank_voucher(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: BankingVoucherCreateRequest,
    request_id: str | None,
    ip_address: str | None,
    auto_commit: bool = True,
) -> Voucher:
    """Create and post a Cash/Bank Payment, Receipt, or Contra voucher with cheque/UTR instrument metadata."""
    try:
        bank_ledger = db.scalar(
            select(Ledger).where(
                Ledger.id == payload.bank_or_cash_ledger_id,
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
                Ledger.status == "ACTIVE",
            )
        )
        if bank_ledger is None or bank_ledger.ledger_type not in ("BANK", "CASH"):
            raise AppError(
                code="INVALID_TREASURY_LEDGER",
                message="Primary treasury ledger must be an ACTIVE 'BANK' or 'CASH' ledger.",
                status_code=422,
            )

        contra_ledger = db.scalar(
            select(Ledger).where(
                Ledger.id == payload.contra_ledger_id,
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
                Ledger.status == "ACTIVE",
            )
        )
        if contra_ledger is None:
            raise AppError(code="LEDGER_NOT_FOUND", message="Contra ledger not found.", status_code=404)
        if payload.voucher_type == "CONTRA" and contra_ledger.ledger_type not in ("BANK", "CASH"):
            raise AppError(
                code="INVALID_CONTRA_LEDGER",
                message="CONTRA vouchers require both sides to be BANK or CASH ledgers.",
                status_code=422,
            )

        bank_account = db.scalar(
            select(BankAccount).where(
                BankAccount.company_id == company.id,
                BankAccount.ledger_id == bank_ledger.id,
                BankAccount.is_active.is_(True),
            )
        )

        leaf: ChequeLeaf | None = None
        instr_no = payload.instrument_number.strip() if payload.instrument_number else None
        if payload.cheque_leaf_id is not None:
            leaf = db.scalar(
                select(ChequeLeaf).where(
                    ChequeLeaf.id == payload.cheque_leaf_id,
                    ChequeLeaf.company_id == company.id,
                )
            )
            if leaf is None:
                raise AppError(code="CHEQUE_LEAF_NOT_FOUND", message="Selected cheque leaf not found.", status_code=404)
            if leaf.status != "AVAILABLE":
                raise AppError(
                    code="CHEQUE_NOT_AVAILABLE",
                    message=f"Cheque {leaf.cheque_number} is {leaf.status} and cannot be issued.",
                    status_code=409,
                )
            if bank_account is not None and leaf.bank_account_id != bank_account.id:
                raise AppError(
                    code="CHEQUE_BANK_MISMATCH",
                    message="Cheque leaf belongs to a different bank account.",
                    status_code=422,
                )
            instr_no = leaf.cheque_number

        amt = _q4(payload.amount)
        # RECEIPT: Dr Bank/Cash, Cr Contra
        # PAYMENT: Cr Bank/Cash, Dr Contra
        # CONTRA: Dr bank_or_cash_ledger (deposit) or Cr (transfer out) -> treat contra_ledger as source, bank_or_cash as destination OR match voucher convention cleanly:
        # In CONTRA via banking screen: "Debit To (Receiving Bank/Cash)" = bank_or_cash_ledger_id, "Credit From" = contra_ledger_id
        if payload.voucher_type in ("RECEIPT", "CONTRA"):
            bank_line = VoucherLineInput(
                ledger_id=bank_ledger.id,
                debit_amount=amt,
                credit_amount=Decimal("0"),
                cost_centre_id=payload.cost_centre_id,
                party_reference=instr_no or payload.utr_reference,
            )
            contra_line = VoucherLineInput(
                ledger_id=contra_ledger.id,
                debit_amount=Decimal("0"),
                credit_amount=amt,
                cost_centre_id=payload.cost_centre_id,
                party_reference=instr_no or payload.utr_reference,
            )
        else:  # PAYMENT
            bank_line = VoucherLineInput(
                ledger_id=bank_ledger.id,
                debit_amount=Decimal("0"),
                credit_amount=amt,
                cost_centre_id=payload.cost_centre_id,
                party_reference=instr_no or payload.utr_reference,
            )
            contra_line = VoucherLineInput(
                ledger_id=contra_ledger.id,
                debit_amount=amt,
                credit_amount=Decimal("0"),
                cost_centre_id=payload.cost_centre_id,
                party_reference=instr_no or payload.utr_reference,
            )

        draft = create_draft_voucher(
            db,
            ctx=ctx,
            company=company,
            payload=VoucherCreateRequest(
                financial_year_id=payload.financial_year_id or (ctx.financial_year.id if ctx.financial_year else None),
                branch_id=payload.branch_id,
                voucher_type=payload.voucher_type,
                voucher_date=payload.voucher_date,
                posting_date=payload.voucher_date,
                currency_code=bank_ledger.currency_code,
                exchange_rate=Decimal("1.000000"),
                reference_number=instr_no or payload.utr_reference,
                reference_date=payload.instrument_date or payload.voucher_date,
                narration=payload.narration.strip(),
                lines=[bank_line, contra_line],
            ),
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )

        voucher_obj = draft
        if payload.post_immediately:
            voucher_obj = post_voucher(
                db,
                ctx=ctx,
                company=company,
                voucher_id=draft.id,
                idempotency_key=f"bank-v-{draft.id}",
                request_id=request_id,
                ip_address=ip_address,
                auto_commit=False,
            )

        je = next((j for j in voucher_obj.journal_entries if j.ledger_id == bank_ledger.id), None)
        if bank_account is not None:
            db.add(
                BankPaymentInstrument(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    bank_account_id=bank_account.id,
                    voucher_id=voucher_obj.id,
                    journal_entry_id=je.id if je else None,
                    payment_mode=payload.payment_mode,
                    instrument_number=instr_no,
                    instrument_date=payload.instrument_date or payload.voucher_date,
                    utr_reference=payload.utr_reference.strip() if payload.utr_reference else None,
                    counterparty_name=payload.counterparty_name.strip() if payload.counterparty_name else contra_ledger.name,
                    cheque_leaf_id=leaf.id if leaf else None,
                    clearance_status="PENDING",
                )
            )
            if leaf is not None:
                leaf.status = "ISSUED"
                leaf.voucher_id = voucher_obj.id
                leaf.payee_name = payload.counterparty_name or contra_ledger.name
                leaf.issue_date = payload.instrument_date or payload.voucher_date
                leaf.amount = amt
                # Advance cheque book next_number when issuing the sequential next leaf
                book = db.get(ChequeBook, leaf.cheque_book_id)
                if book is not None and book.next_number <= book.end_number:
                    expected_str = f"{book.series_prefix}{book.next_number:0{book.padding}d}"
                    if leaf.cheque_number == expected_str:
                        book.next_number += 1

        if auto_commit:
            db.commit()
        else:
            db.flush()
    except Exception:
        if auto_commit:
            db.rollback()
        raise

    return db.scalar(
        select(Voucher)
        .options(joinedload(Voucher.lines), joinedload(Voucher.journal_entries))
        .where(Voucher.id == voucher_obj.id)
    )  # type: ignore[return-value]


def import_bank_statement(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    bank_account_id: uuid.UUID,
    mapping_id: uuid.UUID | None,
    file_name: str,
    file_format: str,
    file_bytes: bytes,
    request_id: str | None,
    ip_address: str | None,
) -> BankStatementImport:
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    target_map_id = mapping_id or acct.default_import_mapping_id
    if target_map_id is None:
        raise AppError(
            code="IMPORT_MAPPING_REQUIRED",
            message="Select a configured Bank Import Mapping before uploading statement.",
            status_code=422,
        )
    mapping = db.scalar(
        select(BankImportMapping).where(
            BankImportMapping.id == target_map_id, BankImportMapping.company_id == company.id
        )
    )
    if mapping is None:
        raise AppError(code="IMPORT_MAPPING_NOT_FOUND", message="Bank import mapping not found.", status_code=404)

    try:
        parsed_rows = parse_statement_file(
            bank_account_id=acct.id,
            file_bytes=file_bytes,
            file_format=file_format.upper(),
            mapping=mapping,
        )
    except ValueError as exc:
        raise AppError(
            code="STATEMENT_PARSE_ERROR",
            message=str(exc),
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        ) from exc

    if not parsed_rows:
        raise AppError(
            code="EMPTY_STATEMENT",
            message="No transaction rows parsed from bank statement file.",
            status_code=422,
        )

    existing_fps = set(
        db.scalars(
            select(BankStatementLine.fingerprint_hash).where(
                BankStatementLine.bank_account_id == acct.id,
                BankStatementLine.is_duplicate.is_(False),
            )
        ).all()
    )

    file_hash = hashlib.sha256(file_bytes).hexdigest()
    closing_bal = next((r.balance_after for r in reversed(parsed_rows) if r.balance_after is not None), None)

    batch = BankStatementImport(
        organization_id=ctx.organization.id,
        company_id=company.id,
        bank_account_id=acct.id,
        mapping_id=mapping.id,
        file_name=file_name[:200],
        file_format=file_format.upper(),
        file_sha256=file_hash,
        total_rows=len(parsed_rows),
        imported_rows=0,
        duplicate_rows=0,
        statement_closing_balance=closing_bal,
        imported_by_user_id=ctx.user.id,
    )
    db.add(batch)
    db.flush()

    dup_count = 0
    imp_count = 0
    stmt_lines: list[BankStatementLine] = []
    for row in parsed_rows:
        is_dup = row.fingerprint_hash in existing_fps
        if is_dup:
            dup_count += 1
        else:
            imp_count += 1
            existing_fps.add(row.fingerprint_hash)

        stmt_lines.append(
            BankStatementLine(
                organization_id=ctx.organization.id,
                company_id=company.id,
                import_id=batch.id,
                bank_account_id=acct.id,
                row_number=row.row_number,
                txn_date=row.txn_date,
                value_date=row.value_date,
                direction=row.direction,
                amount=row.amount,
                balance_after=row.balance_after,
                description=row.description,
                reference_number=row.reference_number,
                fingerprint_hash=row.fingerprint_hash,
                is_duplicate=is_dup,
                match_status="DUPLICATE_SKIPPED" if is_dup else "UNMATCHED",
            )
        )

    batch.imported_rows = imp_count
    batch.duplicate_rows = dup_count
    db.add_all(stmt_lines)

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.statement.imported",
        entity_type="bank_statement_import",
        entity_id=str(batch.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "bank_account_id": str(acct.id),
            "file_name": batch.file_name,
            "imported_rows": imp_count,
            "duplicate_rows": dup_count,
        },
    )
    db.commit()
    return db.scalar(
        select(BankStatementImport)
        .options(joinedload(BankStatementImport.lines))
        .where(BankStatementImport.id == batch.id)
    )  # type: ignore[return-value]


def _get_book_transactions(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    acct: BankAccount,
    as_of_date: date | None = None,
    only_unreconciled: bool = False,
) -> list[BankBookTransactionRow]:
    stmt = (
        select(JournalEntry, Voucher)
        .join(Voucher, JournalEntry.voucher_id == Voucher.id)
        .where(
            JournalEntry.organization_id == ctx.organization.id,
            JournalEntry.company_id == company.id,
            JournalEntry.ledger_id == acct.ledger_id,
            Voucher.status == "POSTED",
        )
        .order_by(asc(JournalEntry.entry_date), asc(JournalEntry.created_at))
    )
    if as_of_date is not None:
        stmt = stmt.where(JournalEntry.entry_date <= as_of_date)

    rows = db.execute(stmt).all()
    if not rows:
        return []

    je_ids = [je.id for je, _ in rows]
    matched_sums = dict(
        db.execute(
            select(BankReconciliationMatch.journal_entry_id, func.coalesce(func.sum(BankReconciliationMatch.matched_amount), 0))
            .where(
                BankReconciliationMatch.company_id == company.id,
                BankReconciliationMatch.journal_entry_id.in_(je_ids),
                BankReconciliationMatch.is_active.is_(True),
            )
            .group_by(BankReconciliationMatch.journal_entry_id)
        ).all()
    )
    instr_by_je = {
        i.journal_entry_id: i
        for i in db.scalars(
            select(BankPaymentInstrument).where(
                BankPaymentInstrument.company_id == company.id,
                BankPaymentInstrument.journal_entry_id.in_(je_ids),
            )
        ).all()
        if i.journal_entry_id is not None
    }

    result: list[BankBookTransactionRow] = []
    for je, v in rows:
        is_debit = je.base_debit_amount > 0
        amt = _q4(je.base_debit_amount if is_debit else je.base_credit_amount)
        rec = _q4(Decimal(str(matched_sums.get(je.id, 0))))
        rem = _q4(max(Decimal("0.0000"), amt - rec))
        if only_unreconciled and rem <= Decimal("0.0000"):
            continue
        instr = instr_by_je.get(je.id)
        result.append(
            BankBookTransactionRow(
                journal_entry_id=je.id,
                voucher_id=v.id,
                voucher_number=v.voucher_number,
                voucher_type=v.voucher_type,
                posting_date=je.entry_date,
                direction="DEBIT" if is_debit else "CREDIT",
                amount=str(amt),
                reconciled_amount=str(rec),
                remaining_amount=str(rem),
                payment_mode=instr.payment_mode if instr else None,
                instrument_number=(instr.instrument_number if instr else v.reference_number),
                utr_reference=instr.utr_reference if instr else None,
                counterparty_name=instr.counterparty_name if instr else None,
                narration=v.narration,
            )
        )
    return result


def suggest_matches_for_statement_line(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    statement_line_id: uuid.UUID,
) -> list[MatchCandidateSuggestion]:
    """Return scored GL book transaction suggestions for explicit user review (never auto-posted)."""
    stmt_line = db.scalar(
        select(BankStatementLine).where(
            BankStatementLine.id == statement_line_id,
            BankStatementLine.organization_id == ctx.organization.id,
            BankStatementLine.company_id == company.id,
        )
    )
    if stmt_line is None:
        raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="Bank statement line not found.", status_code=404)

    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=stmt_line.bank_account_id)
    unreconciled = _get_book_transactions(db, ctx=ctx, company=company, acct=acct, only_unreconciled=True)

    # Bank Statement CR (deposit) <-> Bank Book DEBIT; Statement DR (withdrawal) <-> Bank Book CREDIT
    expected_book_dir = "DEBIT" if stmt_line.direction == "CR" else "CREDIT"
    stmt_rem = _q4(stmt_line.amount - stmt_line.reconciled_amount)
    stmt_haystack = f"{stmt_line.reference_number or ''} {stmt_line.description}".upper()

    candidates: list[MatchCandidateSuggestion] = []
    for book in unreconciled:
        if book.direction != expected_book_dir:
            continue
        score = 0
        reasons: list[str] = []
        book_rem = Decimal(book.remaining_amount)

        if book_rem == stmt_rem:
            score += 50
            reasons.append("EXACT_AMOUNT")
        elif book_rem < stmt_rem:
            score += 15
            reasons.append("PARTIAL_OR_BATCH_COMPONENT")

        for ref_token in (book.instrument_number, book.utr_reference, book.voucher_number):
            if ref_token and len(ref_token.strip()) >= 3 and ref_token.strip().upper() in stmt_haystack:
                score += 35
                reasons.append(f"REF_MATCH:{ref_token.strip()}")
                break

        day_diff = abs((stmt_line.txn_date - book.posting_date).days)
        if day_diff <= 3:
            score += 15
            reasons.append(f"DATE_WITHIN_{day_diff}D")
        elif day_diff <= 10:
            score += 5
            reasons.append(f"DATE_WITHIN_{day_diff}D")

        if score > 0:
            candidates.append(
                MatchCandidateSuggestion(
                    journal_entry_id=book.journal_entry_id,
                    voucher_id=book.voucher_id,
                    voucher_number=book.voucher_number,
                    voucher_type=book.voucher_type,
                    posting_date=book.posting_date,
                    amount=book.amount,
                    remaining_amount=book.remaining_amount,
                    payment_mode=book.payment_mode,
                    instrument_number=book.instrument_number,
                    utr_reference=book.utr_reference,
                    narration=book.narration,
                    confidence_score=min(100, score),
                    match_reasons=reasons,
                )
            )

    candidates.sort(key=lambda c: (-c.confidence_score, c.posting_date))
    return candidates[:15]


def _sync_instrument_and_cheque_clearance(
    db: Session,
    *,
    journal_entry_id: uuid.UUID,
    fully_cleared: bool,
    clearance_date: date | None,
) -> None:
    instr = db.scalar(
        select(BankPaymentInstrument).where(BankPaymentInstrument.journal_entry_id == journal_entry_id)
    )
    if instr is not None:
        instr.clearance_status = "CLEARED" if fully_cleared else "PENDING"
        instr.cleared_date = clearance_date if fully_cleared else None
        if instr.cheque_leaf_id is not None:
            leaf = db.get(ChequeLeaf, instr.cheque_leaf_id)
            if leaf is not None and leaf.status in ("ISSUED", "CLEARED"):
                leaf.status = "CLEARED" if fully_cleared else "ISSUED"
                leaf.clearing_date = clearance_date if fully_cleared else None


def reconcile_statement_line(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: ReconcileStatementRequest,
    request_id: str | None,
    ip_address: str | None,
) -> BankStatementLine:
    """Apply explicit 1:1, many:1 (multi-JE to 1 statement line), or partial reconciliation."""
    try:
        stmt_line = db.scalar(
            select(BankStatementLine).where(
                BankStatementLine.id == payload.statement_line_id,
                BankStatementLine.organization_id == ctx.organization.id,
                BankStatementLine.company_id == company.id,
            )
        )
        if stmt_line is None:
            raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="Bank statement line not found.", status_code=404)
        if stmt_line.is_duplicate or stmt_line.match_status == "DUPLICATE_SKIPPED":
            raise AppError(code="DUPLICATE_STATEMENT_LINE", message="Duplicate statement lines cannot be reconciled.", status_code=409)

        acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=stmt_line.bank_account_id)
        stmt_rem = _q4(stmt_line.amount - stmt_line.reconciled_amount)
        alloc_sum = _q4(sum((a.matched_amount for a in payload.allocations), Decimal("0.0000")))
        if alloc_sum > stmt_rem:
            raise AppError(
                code="MATCH_EXCEEDS_STATEMENT_LINE",
                message=f"Total matched amount ({alloc_sum}) exceeds remaining statement amount ({stmt_rem}).",
                status_code=422,
            )

        expected_book_dir = "DEBIT" if stmt_line.direction == "CR" else "CREDIT"

        for alloc in payload.allocations:
            je = db.scalar(
                select(JournalEntry).where(
                    JournalEntry.id == alloc.journal_entry_id,
                    JournalEntry.company_id == company.id,
                    JournalEntry.ledger_id == acct.ledger_id,
                )
            )
            if je is None:
                raise AppError(code="JOURNAL_ENTRY_NOT_FOUND", message="Bank book journal entry not found.", status_code=404)

            je_dir = "DEBIT" if je.base_debit_amount > 0 else "CREDIT"
            if je_dir != expected_book_dir:
                raise AppError(
                    code="DIRECTION_MISMATCH",
                    message=f"Statement line direction {stmt_line.direction} cannot match book {je_dir} entry.",
                    status_code=422,
                )

            je_amt = _q4(je.base_debit_amount if je_dir == "DEBIT" else je.base_credit_amount)
            already_matched = _q4(
                Decimal(
                    str(
                        db.scalar(
                            select(func.coalesce(func.sum(BankReconciliationMatch.matched_amount), 0)).where(
                                BankReconciliationMatch.journal_entry_id == je.id,
                                BankReconciliationMatch.is_active.is_(True),
                            )
                        )
                        or 0
                    )
                )
            )
            je_rem = _q4(je_amt - already_matched)
            alloc_amt = _q4(alloc.matched_amount)
            if alloc_amt > je_rem:
                raise AppError(
                    code="MATCH_EXCEEDS_BOOK_ENTRY",
                    message=f"Allocated amount ({alloc_amt}) exceeds unreconciled book entry amount ({je_rem}).",
                    status_code=422,
                )

            db.add(
                BankReconciliationMatch(
                    organization_id=ctx.organization.id,
                    company_id=company.id,
                    statement_line_id=stmt_line.id,
                    journal_entry_id=je.id,
                    matched_amount=alloc_amt,
                    match_kind=payload.match_kind,
                    notes=payload.notes,
                    matched_by_user_id=ctx.user.id,
                )
            )
            _sync_instrument_and_cheque_clearance(
                db,
                journal_entry_id=je.id,
                fully_cleared=(je_rem == alloc_amt),
                clearance_date=stmt_line.value_date or stmt_line.txn_date,
            )

        stmt_line.reconciled_amount = _q4(stmt_line.reconciled_amount + alloc_sum)
        stmt_line.match_status = "MATCHED" if stmt_line.reconciled_amount == stmt_line.amount else "PARTIALLY_MATCHED"
        stmt_line.reconciled_at = utcnow()
        stmt_line.reconciled_by_user_id = ctx.user.id

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="banking.reconciliation.matched",
            entity_type="bank_statement_line",
            entity_id=str(stmt_line.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"matched_amount": str(alloc_sum), "status": stmt_line.match_status},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(stmt_line)
    return stmt_line


def reconcile_many_to_one(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    bank_account_id: uuid.UUID,
    payload: ReconcileManyToOneRequest,
    request_id: str | None,
    ip_address: str | None,
) -> list[BankStatementLine]:
    """Reconcile N statement lines against M journal entries when batch totals agree."""
    try:
        acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
        stmt_lines = list(
            db.scalars(
                select(BankStatementLine)
                .where(
                    BankStatementLine.company_id == company.id,
                    BankStatementLine.bank_account_id == acct.id,
                    BankStatementLine.id.in_(payload.statement_line_ids),
                    BankStatementLine.is_duplicate.is_(False),
                )
                .order_by(asc(BankStatementLine.row_number))
            ).all()
        )
        if len(stmt_lines) != len(set(payload.statement_line_ids)):
            raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="One or more statement lines not found.", status_code=404)

        book_rows = _get_book_transactions(db, ctx=ctx, company=company, acct=acct, only_unreconciled=True)
        selected_books = [b for b in book_rows if b.journal_entry_id in set(payload.journal_entry_ids)]
        if len(selected_books) != len(set(payload.journal_entry_ids)):
            raise AppError(code="JOURNAL_ENTRY_NOT_FOUND", message="One or more unreconciled book entries not found.", status_code=404)

        dirs = {s.direction for s in stmt_lines}
        if len(dirs) != 1:
            raise AppError(code="MIXED_DIRECTIONS", message="All statement lines in batch match must have the same direction.", status_code=422)
        stmt_dir = next(iter(dirs))
        expected_book_dir = "DEBIT" if stmt_dir == "CR" else "CREDIT"
        if any(b.direction != expected_book_dir for b in selected_books):
            raise AppError(code="DIRECTION_MISMATCH", message="Book entries must match statement direction.", status_code=422)

        stmt_rem_map = {s.id: _q4(s.amount - s.reconciled_amount) for s in stmt_lines}
        book_rem_map = {b.journal_entry_id: Decimal(b.remaining_amount) for b in selected_books}
        total_stmt_rem = _q4(sum(stmt_rem_map.values(), Decimal("0.0000")))
        total_book_rem = _q4(sum(book_rem_map.values(), Decimal("0.0000")))

        if total_stmt_rem != total_book_rem or total_stmt_rem <= Decimal("0"):
            raise AppError(
                code="BATCH_TOTAL_MISMATCH",
                message=f"Selected statement remaining ({total_stmt_rem}) must equal selected book remaining ({total_book_rem}).",
                status_code=422,
            )

        # Two-pointer exact allocation across statement_lines x journal_entries
        s_idx = 0
        b_idx = 0
        while s_idx < len(stmt_lines) and b_idx < len(selected_books):
            s = stmt_lines[s_idx]
            b = selected_books[b_idx]
            take = _q4(min(stmt_rem_map[s.id], book_rem_map[b.journal_entry_id]))
            if take > 0:
                db.add(
                    BankReconciliationMatch(
                        organization_id=ctx.organization.id,
                        company_id=company.id,
                        statement_line_id=s.id,
                        journal_entry_id=b.journal_entry_id,
                        matched_amount=take,
                        match_kind="MANUAL",
                        notes=payload.notes or "Many-to-one / batch match",
                        matched_by_user_id=ctx.user.id,
                    )
                )
                stmt_rem_map[s.id] = _q4(stmt_rem_map[s.id] - take)
                book_rem_map[b.journal_entry_id] = _q4(book_rem_map[b.journal_entry_id] - take)
                s.reconciled_amount = _q4(s.reconciled_amount + take)
                s.match_status = "MATCHED" if s.reconciled_amount == s.amount else "PARTIALLY_MATCHED"
                s.reconciled_at = utcnow()
                s.reconciled_by_user_id = ctx.user.id
                _sync_instrument_and_cheque_clearance(
                    db,
                    journal_entry_id=b.journal_entry_id,
                    fully_cleared=(book_rem_map[b.journal_entry_id] == Decimal("0.0000")),
                    clearance_date=s.value_date or s.txn_date,
                )
            if stmt_rem_map[s.id] == Decimal("0.0000"):
                s_idx += 1
            if book_rem_map[b.journal_entry_id] == Decimal("0.0000"):
                b_idx += 1

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="banking.reconciliation.batch_matched",
            entity_type="bank_account",
            entity_id=str(acct.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"total_matched": str(total_stmt_rem), "statement_count": len(stmt_lines), "book_count": len(selected_books)},
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return stmt_lines


def mark_statement_exception(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    statement_line_id: uuid.UUID,
    payload: MarkExceptionRequest,
    request_id: str | None,
    ip_address: str | None,
) -> BankStatementLine:
    stmt_line = db.scalar(
        select(BankStatementLine).where(
            BankStatementLine.id == statement_line_id,
            BankStatementLine.organization_id == ctx.organization.id,
            BankStatementLine.company_id == company.id,
        )
    )
    if stmt_line is None:
        raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="Statement line not found.", status_code=404)
    if stmt_line.match_status == "MATCHED":
        raise AppError(code="ALREADY_MATCHED", message="Unmatch line before flagging as exception.", status_code=409)

    stmt_line.match_status = "EXCEPTION"
    stmt_line.exception_reason = payload.exception_reason.strip()
    stmt_line.variance_amount = _q4(payload.variance_amount)
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.statement.exception_marked",
        entity_type="bank_statement_line",
        entity_id=str(stmt_line.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"reason": stmt_line.exception_reason, "variance": str(stmt_line.variance_amount)},
    )
    db.commit()
    db.refresh(stmt_line)
    return stmt_line


def explicit_authorize_post_statement_line(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    statement_line_id: uuid.UUID,
    payload: ExplicitAuthorizedPostRequest,
    request_id: str | None,
    ip_address: str | None,
) -> BankStatementLine:
    """Explicitly authorized GL posting for an unmatched statement line (never called automatically)."""
    try:
        stmt_line = db.scalar(
            select(BankStatementLine).where(
                BankStatementLine.id == statement_line_id,
                BankStatementLine.organization_id == ctx.organization.id,
                BankStatementLine.company_id == company.id,
            )
        )
        if stmt_line is None:
            raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="Statement line not found.", status_code=404)
        if stmt_line.is_duplicate or stmt_line.match_status == "MATCHED":
            raise AppError(code="STATEMENT_LINE_NOT_OPEN", message="Only open/exception non-duplicate lines can be explicitly posted.", status_code=409)

        rem_amt = _q4(stmt_line.amount - stmt_line.reconciled_amount)
        if rem_amt <= 0:
            raise AppError(code="NO_REMAINING_AMOUNT", message="No remaining amount to post.", status_code=422)

        expected_vtype = "RECEIPT" if stmt_line.direction == "CR" else "PAYMENT"
        if payload.voucher_type != expected_vtype:
            raise AppError(
                code="VOUCHER_TYPE_MISMATCH",
                message=f"Statement {stmt_line.direction} line requires '{expected_vtype}' voucher type.",
                status_code=422,
            )

        acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=stmt_line.bank_account_id)
        voucher = create_cash_or_bank_voucher(
            db,
            ctx=ctx,
            company=company,
            payload=BankingVoucherCreateRequest(
                voucher_type=payload.voucher_type,
                voucher_date=stmt_line.txn_date,
                bank_or_cash_ledger_id=acct.ledger_id,
                contra_ledger_id=payload.contra_ledger_id,
                amount=rem_amt,
                payment_mode=payload.payment_mode,
                utr_reference=stmt_line.reference_number,
                narration=f"{payload.narration.strip()} [Auth: {payload.authorization_note.strip()}]",
                post_immediately=True,
            ),
            request_id=request_id,
            ip_address=ip_address,
            auto_commit=False,
        )
        je = next(j for j in voucher.journal_entries if j.ledger_id == acct.ledger_id)
        db.add(
            BankReconciliationMatch(
                organization_id=ctx.organization.id,
                company_id=company.id,
                statement_line_id=stmt_line.id,
                journal_entry_id=je.id,
                matched_amount=rem_amt,
                match_kind="EXPLICIT_AUTHORIZED_POST",
                notes=f"Authorized by {ctx.user.email}: {payload.authorization_note.strip()}",
                matched_by_user_id=ctx.user.id,
            )
        )
        _sync_instrument_and_cheque_clearance(
            db,
            journal_entry_id=je.id,
            fully_cleared=True,
            clearance_date=stmt_line.value_date or stmt_line.txn_date,
        )
        stmt_line.reconciled_amount = stmt_line.amount
        stmt_line.match_status = "MATCHED"
        stmt_line.exception_reason = None
        stmt_line.reconciled_at = utcnow()
        stmt_line.reconciled_by_user_id = ctx.user.id

        record_audit_event(
            db,
            organization_id=ctx.organization.id,
            company_id=company.id,
            actor_user_id=ctx.user.id,
            actor_email=ctx.user.email,
            action="banking.statement.explicit_authorized_post",
            entity_type="bank_statement_line",
            entity_id=str(stmt_line.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={
                "voucher_number": voucher.voucher_number,
                "amount": str(rem_amt),
                "authorization_note": payload.authorization_note,
            },
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(stmt_line)
    return stmt_line


def unmatch_statement_line(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    statement_line_id: uuid.UUID,
    payload: UnmatchRequest,
    request_id: str | None,
    ip_address: str | None,
) -> BankStatementLine:
    stmt_line = db.scalar(
        select(BankStatementLine)
        .options(joinedload(BankStatementLine.matches))
        .where(
            BankStatementLine.id == statement_line_id,
            BankStatementLine.organization_id == ctx.organization.id,
            BankStatementLine.company_id == company.id,
        )
    )
    if stmt_line is None:
        raise AppError(code="STATEMENT_LINE_NOT_FOUND", message="Statement line not found.", status_code=404)

    active_matches = [m for m in stmt_line.matches if m.is_active]
    if not active_matches:
        raise AppError(code="NO_ACTIVE_MATCHES", message="Statement line has no active matches.", status_code=409)

    for m in active_matches:
        m.is_active = False
        m.unmatched_by_user_id = ctx.user.id
        m.unmatched_at = utcnow()
        m.unmatch_reason = payload.reason.strip()
        _sync_instrument_and_cheque_clearance(
            db, journal_entry_id=m.journal_entry_id, fully_cleared=False, clearance_date=None
        )

    stmt_line.reconciled_amount = Decimal("0.0000")
    stmt_line.match_status = "UNMATCHED"
    stmt_line.reconciled_at = None
    stmt_line.reconciled_by_user_id = None

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="banking.reconciliation.unmatched",
        entity_type="bank_statement_line",
        entity_id=str(stmt_line.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"reason": payload.reason.strip()},
    )
    db.commit()
    db.refresh(stmt_line)
    return stmt_line


def get_bank_reconciliation_statement(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    bank_account_id: uuid.UUID,
    as_of_date: date,
) -> BankReconciliationStatementResponse:
    """Build exact GL-tied Bank Reconciliation Statement (BRS) and outstanding cheques/deposits."""
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    book_bal = _compute_ledger_balance_as_of(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        ledger_id=acct.ledger_id,
        as_of_date=as_of_date,
    )

    unreconciled_books = _get_book_transactions(
        db, ctx=ctx, company=company, acct=acct, as_of_date=as_of_date, only_unreconciled=True
    )
    # Book CREDIT (payment/cheque issued not presented at bank yet) adds back to reconcile book -> bank
    unpresented_payments = [b for b in unreconciled_books if b.direction == "CREDIT"]
    # Book DEBIT (deposit recorded in books not yet credited by bank) subtracts to reconcile book -> bank
    deposits_in_transit = [b for b in unreconciled_books if b.direction == "DEBIT"]

    unp_total = _q4(sum((Decimal(b.remaining_amount) for b in unpresented_payments), Decimal("0.0000")))
    dep_total = _q4(sum((Decimal(b.remaining_amount) for b in deposits_in_transit), Decimal("0.0000")))
    reconciled_book_bal = _q4(book_bal + unp_total - dep_total)

    stmt_open = list(
        db.scalars(
            select(BankStatementLine)
            .where(
                BankStatementLine.bank_account_id == acct.id,
                BankStatementLine.txn_date <= as_of_date,
                BankStatementLine.is_duplicate.is_(False),
                BankStatementLine.match_status != "MATCHED",
            )
            .order_by(asc(BankStatementLine.txn_date), asc(BankStatementLine.row_number))
        ).all()
    )
    unmatched_cr = [serialize_statement_line(s) for s in stmt_open if s.direction == "CR"]
    unmatched_dr = [serialize_statement_line(s) for s in stmt_open if s.direction == "DR"]
    unmatched_cr_total = _q4(sum((Decimal(s.remaining_amount) for s in unmatched_cr), Decimal("0.0000")))
    unmatched_dr_total = _q4(sum((Decimal(s.remaining_amount) for s in unmatched_dr), Decimal("0.0000")))
    exception_cnt = sum(1 for s in stmt_open if s.match_status == "EXCEPTION")

    latest_stmt_row = db.scalar(
        select(BankStatementLine)
        .where(
            BankStatementLine.bank_account_id == acct.id,
            BankStatementLine.txn_date <= as_of_date,
            BankStatementLine.is_duplicate.is_(False),
            BankStatementLine.balance_after.is_not(None),
        )
        .order_by(desc(BankStatementLine.txn_date), desc(BankStatementLine.row_number))
    )
    latest_stmt_bal = latest_stmt_row.balance_after if latest_stmt_row else None

    diff: Decimal | None = None
    is_rec = False
    if latest_stmt_bal is not None:
        implied_bank_bal = _q4(reconciled_book_bal + unmatched_cr_total - unmatched_dr_total)
        diff = _q4(latest_stmt_bal - implied_bank_bal)
        is_rec = (
            diff == Decimal("0.0000")
            and len(unmatched_cr) == 0
            and len(unmatched_dr) == 0
            and len(unpresented_payments) == 0
            and len(deposits_in_transit) == 0
        )

    return BankReconciliationStatementResponse(
        bank_account_id=acct.id,
        account_name=acct.account_name,
        account_number_masked=acct.account_number_masked,
        as_of_date=as_of_date,
        book_balance_as_of_date=str(book_bal),
        unpresented_cheques_and_payments=unpresented_payments,
        unpresented_payments_total=str(unp_total),
        deposits_in_transit=deposits_in_transit,
        deposits_in_transit_total=str(dep_total),
        reconciled_book_balance=str(reconciled_book_bal),
        unmatched_statement_credits=unmatched_cr,
        unmatched_statement_credits_total=str(unmatched_cr_total),
        unmatched_statement_debits=unmatched_dr,
        unmatched_statement_debits_total=str(unmatched_dr_total),
        exception_lines_count=exception_cnt,
        latest_statement_balance=str(latest_stmt_bal) if latest_stmt_bal is not None else None,
        reconciliation_difference=str(diff) if diff is not None else None,
        is_reconciled=is_rec,
    )


def get_cash_flow_analysis(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    from_date: date,
    to_date: date,
) -> CashFlowAnalysisResponse:
    """Compute consolidated Cash & Bank liquidity inflows/outflows, uncleared float, and mode breakdown."""
    treasury_ledgers = list(
        db.scalars(
            select(Ledger)
            .where(
                Ledger.organization_id == ctx.organization.id,
                Ledger.company_id == company.id,
                Ledger.ledger_type.in_(("BANK", "CASH")),
            )
            .order_by(asc(Ledger.code))
        ).all()
    )
    bank_accts_by_ledger = {
        ba.ledger_id: ba
        for ba in db.scalars(select(BankAccount).where(BankAccount.company_id == company.id)).all()
    }

    fy = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= to_date,
            FinancialYear.end_date >= from_date,
        )
    )

    accounts: list[LiquidityAccountRow] = []
    tot_open = Decimal("0.0000")
    tot_in = Decimal("0.0000")
    tot_out = Decimal("0.0000")
    tot_close = Decimal("0.0000")
    mode_totals: dict[str, Decimal] = defaultdict(lambda: Decimal("0.0000"))

    for led in treasury_ledgers:
        # Opening before from_date
        open_bal = Decimal("0.0000")
        if fy is not None:
            ob = db.scalar(
                select(LedgerOpeningBalance).where(
                    LedgerOpeningBalance.financial_year_id == fy.id,
                    LedgerOpeningBalance.ledger_id == led.id,
                )
            )
            if ob is not None:
                amt = _q4(Decimal(ob.amount))
                open_bal += amt if ob.direction == "DEBIT" else -amt
        pre = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(
                JournalEntry.company_id == company.id,
                JournalEntry.ledger_id == led.id,
                JournalEntry.entry_date < from_date,
            )
        ).one()
        open_bal = _q4(open_bal + Decimal(str(pre[0])) - Decimal(str(pre[1])))

        period = db.execute(
            select(
                func.coalesce(func.sum(JournalEntry.base_debit_amount), 0),
                func.coalesce(func.sum(JournalEntry.base_credit_amount), 0),
            ).where(
                JournalEntry.company_id == company.id,
                JournalEntry.ledger_id == led.id,
                JournalEntry.entry_date >= from_date,
                JournalEntry.entry_date <= to_date,
            )
        ).one()
        inflows = _q4(Decimal(str(period[0])))
        outflows = _q4(Decimal(str(period[1])))
        close_bal = _q4(open_bal + inflows - outflows)

        unc_dep = Decimal("0.0000")
        unc_pmt = Decimal("0.0000")
        acct = bank_accts_by_ledger.get(led.id)
        if acct is not None:
            acct.ledger = led
            unrec = _get_book_transactions(
                db, ctx=ctx, company=company, acct=acct, as_of_date=to_date, only_unreconciled=True
            )
            unc_dep = _q4(sum((Decimal(u.remaining_amount) for u in unrec if u.direction == "DEBIT"), Decimal("0.0000")))
            unc_pmt = _q4(sum((Decimal(u.remaining_amount) for u in unrec if u.direction == "CREDIT"), Decimal("0.0000")))

        avail = _q4(close_bal + unc_pmt - unc_dep)
        accounts.append(
            LiquidityAccountRow(
                ledger_id=led.id,
                ledger_code=led.code,
                ledger_name=led.name,
                ledger_type=led.ledger_type,
                opening_balance=str(open_bal),
                inflows=str(inflows),
                outflows=str(outflows),
                closing_book_balance=str(close_bal),
                uncleared_deposits=str(unc_dep),
                uncleared_payments=str(unc_pmt),
                estimated_available_bank_balance=str(avail),
            )
        )
        tot_open = _q4(tot_open + open_bal)
        tot_in = _q4(tot_in + inflows)
        tot_out = _q4(tot_out + outflows)
        tot_close = _q4(tot_close + close_bal)

    # Breakdown by payment instrument mode
    instr_rows = db.execute(
        select(BankPaymentInstrument, JournalEntry)
        .join(JournalEntry, BankPaymentInstrument.journal_entry_id == JournalEntry.id)
        .where(
            BankPaymentInstrument.company_id == company.id,
            JournalEntry.entry_date >= from_date,
            JournalEntry.entry_date <= to_date,
        )
    ).all()
    for instr, je in instr_rows:
        signed_amt = _q4(je.base_debit_amount - je.base_credit_amount)
        mode_totals[instr.payment_mode] = _q4(mode_totals[instr.payment_mode] + signed_amt)

    return CashFlowAnalysisResponse(
        company_id=company.id,
        from_date=from_date,
        to_date=to_date,
        total_opening_liquidity=str(tot_open),
        total_inflows=str(tot_in),
        total_outflows=str(tot_out),
        net_cash_flow=str(_q4(tot_in - tot_out)),
        total_closing_book_liquidity=str(tot_close),
        accounts=accounts,
        by_payment_mode={k: str(v) for k, v in mode_totals.items()},
    )
