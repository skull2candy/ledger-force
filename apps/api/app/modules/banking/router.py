"""FastAPI endpoints for Banking Masters, Cheques, Statement Import, Reconciliation & Cash Flow."""

import os
import uuid
from datetime import date

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile, status
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.banking.models import (
    BankAccount,
    BankImportMapping,
    BankStatementImport,
    BankStatementLine,
    ChequeBook,
    ChequeLeaf,
)
from app.modules.banking.schemas import (
    BankAccountCreateRequest,
    BankAccountResponse,
    BankAccountRevealResponse,
    BankBookTransactionRow,
    BankImportMappingCreateRequest,
    BankImportMappingResponse,
    BankingVoucherCreateRequest,
    BankReconciliationStatementResponse,
    BankStatementImportResponse,
    BankStatementLineResponse,
    CashFlowAnalysisResponse,
    ChequeBookCreateRequest,
    ChequeBookResponse,
    ChequeLeafResponse,
    ChequeStatusUpdateRequest,
    ExplicitAuthorizedPostRequest,
    MarkExceptionRequest,
    MatchCandidateSuggestion,
    ReconcileManyToOneRequest,
    ReconcileStatementRequest,
    UnmatchRequest,
)
from app.modules.banking.service import (
    _get_book_transactions,
    create_bank_account,
    create_cash_or_bank_voucher,
    create_cheque_book,
    create_import_mapping,
    explicit_authorize_post_statement_line,
    get_authorized_bank_account,
    get_bank_reconciliation_statement,
    get_cash_flow_analysis,
    import_bank_statement,
    mark_statement_exception,
    reconcile_many_to_one,
    reconcile_statement_line,
    reveal_bank_account_number,
    serialize_bank_account,
    serialize_cheque_book,
    serialize_statement_line,
    suggest_matches_for_statement_line,
    unmatch_statement_line,
    update_cheque_leaf_status,
)
from app.modules.companies.service import get_authorized_company
from app.modules.ledger.router import _serialize_voucher
from app.modules.ledger.schemas import VoucherSummaryResponse

router = APIRouter(tags=["banking"])

MAX_STATEMENT_BYTES = 10 * 1024 * 1024  # 10 MB cap


@router.get("/companies/{company_id}/banking/import-mappings", response_model=list[BankImportMappingResponse])
def list_mappings(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[BankImportMappingResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(BankImportMapping)
        .where(BankImportMapping.company_id == company.id)
        .order_by(asc(BankImportMapping.mapping_name))
    ).all()
    return [
        BankImportMappingResponse(
            id=m.id,
            company_id=m.company_id,
            mapping_name=m.mapping_name,
            file_format=m.file_format,  # type: ignore[arg-type]
            header_row_index=m.header_row_index,
            date_column=m.date_column,
            date_format=m.date_format,
            description_column=m.description_column,
            reference_column=m.reference_column,
            debit_column=m.debit_column,
            credit_column=m.credit_column,
            amount_column=m.amount_column,
            dr_cr_column=m.dr_cr_column,
            balance_column=m.balance_column,
            value_date_column=m.value_date_column,
            is_active=m.is_active,
        )
        for m in rows
    ]


@router.post("/companies/{company_id}/banking/import-mappings", response_model=BankImportMappingResponse, status_code=status.HTTP_201_CREATED)
def add_mapping(
    company_id: uuid.UUID,
    payload: BankImportMappingCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> BankImportMappingResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    m = create_import_mapping(db, ctx=ctx, company=company, payload=payload)
    return BankImportMappingResponse(
        id=m.id,
        company_id=m.company_id,
        mapping_name=m.mapping_name,
        file_format=m.file_format,  # type: ignore[arg-type]
        header_row_index=m.header_row_index,
        date_column=m.date_column,
        date_format=m.date_format,
        description_column=m.description_column,
        reference_column=m.reference_column,
        debit_column=m.debit_column,
        credit_column=m.credit_column,
        amount_column=m.amount_column,
        dr_cr_column=m.dr_cr_column,
        balance_column=m.balance_column,
        value_date_column=m.value_date_column,
        is_active=m.is_active,
    )


@router.get("/companies/{company_id}/banking/accounts", response_model=list[BankAccountResponse])
def list_accounts(
    company_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[BankAccountResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = db.scalars(
        select(BankAccount)
        .options(joinedload(BankAccount.ledger))
        .where(BankAccount.company_id == company.id)
        .order_by(asc(BankAccount.account_name))
    ).all()
    return [serialize_bank_account(db, ctx=ctx, company=company, acct=a) for a in rows]


@router.post("/companies/{company_id}/banking/accounts", response_model=BankAccountResponse, status_code=status.HTTP_201_CREATED)
def add_account(
    company_id: uuid.UUID,
    payload: BankAccountCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> BankAccountResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = create_bank_account(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return serialize_bank_account(db, ctx=ctx, company=company, acct=acct)


@router.post("/companies/{company_id}/banking/accounts/{bank_account_id}/reveal-number", response_model=BankAccountRevealResponse)
def reveal_account_number(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:view_sensitive")),
) -> BankAccountRevealResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct, plain = reveal_bank_account_number(
        db,
        ctx=ctx,
        company=company,
        bank_account_id=bank_account_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return BankAccountRevealResponse(
        bank_account_id=acct.id,
        account_number=plain,
        account_number_masked=acct.account_number_masked,
        warning="Sensitive decryption logged in company audit trail.",
    )


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/cheque-books", response_model=list[ChequeBookResponse])
def list_cheque_books(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[ChequeBookResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    books = db.scalars(
        select(ChequeBook).where(ChequeBook.bank_account_id == acct.id).order_by(desc(ChequeBook.created_at))
    ).all()
    return [serialize_cheque_book(db, book=b) for b in books]


@router.post("/companies/{company_id}/banking/accounts/{bank_account_id}/cheque-books", response_model=ChequeBookResponse, status_code=status.HTTP_201_CREATED)
def add_cheque_book(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    payload: ChequeBookCreateRequest,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> ChequeBookResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return create_cheque_book(db, ctx=ctx, company=company, bank_account_id=bank_account_id, payload=payload)


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/cheque-leaves", response_model=list[ChequeLeafResponse])
def list_cheque_leaves(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    status_filter: str | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[ChequeLeafResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    stmt = select(ChequeLeaf).where(ChequeLeaf.bank_account_id == acct.id).order_by(asc(ChequeLeaf.cheque_number))
    if status_filter:
        stmt = stmt.where(ChequeLeaf.status == status_filter.upper())
    leaves = db.scalars(stmt).all()
    return [
        ChequeLeafResponse(
            id=l.id,
            cheque_book_id=l.cheque_book_id,
            bank_account_id=l.bank_account_id,
            cheque_number=l.cheque_number,
            status=l.status,  # type: ignore[arg-type]
            voucher_id=l.voucher_id,
            payee_name=l.payee_name,
            issue_date=l.issue_date,
            amount=str(l.amount) if l.amount is not None else None,
            clearing_date=l.clearing_date,
            remarks=l.remarks,
        )
        for l in leaves
    ]


@router.post("/companies/{company_id}/banking/cheque-leaves/{leaf_id}/status", response_model=ChequeLeafResponse)
def set_cheque_status(
    company_id: uuid.UUID,
    leaf_id: uuid.UUID,
    payload: ChequeStatusUpdateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> ChequeLeafResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    l = update_cheque_leaf_status(
        db,
        ctx=ctx,
        company=company,
        leaf_id=leaf_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return ChequeLeafResponse(
        id=l.id,
        cheque_book_id=l.cheque_book_id,
        bank_account_id=l.bank_account_id,
        cheque_number=l.cheque_number,
        status=l.status,  # type: ignore[arg-type]
        voucher_id=l.voucher_id,
        payee_name=l.payee_name,
        issue_date=l.issue_date,
        amount=str(l.amount) if l.amount is not None else None,
        clearing_date=l.clearing_date,
        remarks=l.remarks,
    )


@router.post("/companies/{company_id}/banking/vouchers", response_model=VoucherSummaryResponse, status_code=status.HTTP_201_CREATED)
def post_banking_voucher(
    company_id: uuid.UUID,
    payload: BankingVoucherCreateRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> VoucherSummaryResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    v = create_cash_or_bank_voucher(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_voucher(db, v)


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/book-transactions", response_model=list[BankBookTransactionRow])
def list_book_transactions(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    only_unreconciled: bool = Query(default=False),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[BankBookTransactionRow]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    return _get_book_transactions(db, ctx=ctx, company=company, acct=acct, only_unreconciled=only_unreconciled)


@router.post("/companies/{company_id}/banking/accounts/{bank_account_id}/statements/import", response_model=BankStatementImportResponse, status_code=status.HTTP_201_CREATED)
async def upload_bank_statement(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    mapping_id: str | None = Form(default=None),
    file_format: str | None = Form(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:write")),
) -> BankStatementImportResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    raw_bytes = await file.read(MAX_STATEMENT_BYTES + 1)
    if len(raw_bytes) > MAX_STATEMENT_BYTES:
        raise AppError(code="FILE_TOO_LARGE", message="Bank statement file exceeds 10 MB limit.", status_code=413)

    fname = file.filename or "statement.csv"
    ext = os.path.splitext(fname)[1].lstrip(".").upper()
    resolved_fmt = (file_format or (ext if ext in ("CSV", "TSV", "XLSX") else "CSV")).upper()
    parsed_map_id = uuid.UUID(mapping_id) if mapping_id else None

    batch = import_bank_statement(
        db,
        ctx=ctx,
        company=company,
        bank_account_id=bank_account_id,
        mapping_id=parsed_map_id,
        file_name=fname,
        file_format=resolved_fmt,
        file_bytes=raw_bytes,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return BankStatementImportResponse(
        id=batch.id,
        bank_account_id=batch.bank_account_id,
        mapping_id=batch.mapping_id,
        file_name=batch.file_name,
        file_format=batch.file_format,  # type: ignore[arg-type]
        total_rows=batch.total_rows,
        imported_rows=batch.imported_rows,
        duplicate_rows=batch.duplicate_rows,
        statement_closing_balance=str(batch.statement_closing_balance) if batch.statement_closing_balance is not None else None,
        created_at=batch.created_at,
        lines=[serialize_statement_line(l) for l in batch.lines],
    )


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/imports", response_model=list[BankStatementImportResponse])
def list_imports(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[BankStatementImportResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    batches = (
        db.scalars(
            select(BankStatementImport)
            .options(joinedload(BankStatementImport.lines))
            .where(BankStatementImport.bank_account_id == acct.id)
            .order_by(desc(BankStatementImport.created_at))
        )
        .unique()
        .all()
    )
    return [
        BankStatementImportResponse(
            id=b.id,
            bank_account_id=b.bank_account_id,
            mapping_id=b.mapping_id,
            file_name=b.file_name,
            file_format=b.file_format,  # type: ignore[arg-type]
            total_rows=b.total_rows,
            imported_rows=b.imported_rows,
            duplicate_rows=b.duplicate_rows,
            statement_closing_balance=str(b.statement_closing_balance) if b.statement_closing_balance is not None else None,
            created_at=b.created_at,
            lines=[serialize_statement_line(l) for l in b.lines],
        )
        for b in batches
    ]


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/statement-lines", response_model=list[BankStatementLineResponse])
def list_statement_lines(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    match_status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[BankStatementLineResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    acct = get_authorized_bank_account(db, ctx=ctx, company=company, bank_account_id=bank_account_id)
    stmt = (
        select(BankStatementLine)
        .where(BankStatementLine.bank_account_id == acct.id)
        .order_by(desc(BankStatementLine.txn_date), asc(BankStatementLine.row_number))
    )
    if match_status:
        stmt = stmt.where(BankStatementLine.match_status == match_status.upper())
    rows = db.scalars(stmt).all()
    return [serialize_statement_line(r) for r in rows]


@router.get("/companies/{company_id}/banking/statement-lines/{statement_line_id}/suggestions", response_model=list[MatchCandidateSuggestion])
def get_suggestions(
    company_id: uuid.UUID,
    statement_line_id: uuid.UUID,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> list[MatchCandidateSuggestion]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return suggest_matches_for_statement_line(db, ctx=ctx, company=company, statement_line_id=statement_line_id)


@router.post("/companies/{company_id}/banking/reconcile", response_model=BankStatementLineResponse)
def reconcile_line(
    company_id: uuid.UUID,
    payload: ReconcileStatementRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:reconcile")),
) -> BankStatementLineResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    line = reconcile_statement_line(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return serialize_statement_line(line)


@router.post("/companies/{company_id}/banking/accounts/{bank_account_id}/reconcile-batch", response_model=list[BankStatementLineResponse])
def reconcile_batch(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    payload: ReconcileManyToOneRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:reconcile")),
) -> list[BankStatementLineResponse]:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    lines = reconcile_many_to_one(
        db,
        ctx=ctx,
        company=company,
        bank_account_id=bank_account_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return [serialize_statement_line(l) for l in lines]


@router.post("/companies/{company_id}/banking/statement-lines/{statement_line_id}/exception", response_model=BankStatementLineResponse)
def flag_exception(
    company_id: uuid.UUID,
    statement_line_id: uuid.UUID,
    payload: MarkExceptionRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:reconcile")),
) -> BankStatementLineResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    line = mark_statement_exception(
        db,
        ctx=ctx,
        company=company,
        statement_line_id=statement_line_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return serialize_statement_line(line)


@router.post("/companies/{company_id}/banking/statement-lines/{statement_line_id}/authorize-post", response_model=BankStatementLineResponse)
def authorize_post_statement_line(
    company_id: uuid.UUID,
    statement_line_id: uuid.UUID,
    payload: ExplicitAuthorizedPostRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:authorize_post")),
) -> BankStatementLineResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    line = explicit_authorize_post_statement_line(
        db,
        ctx=ctx,
        company=company,
        statement_line_id=statement_line_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return serialize_statement_line(line)


@router.post("/companies/{company_id}/banking/statement-lines/{statement_line_id}/unmatch", response_model=BankStatementLineResponse)
def unmatch_line(
    company_id: uuid.UUID,
    statement_line_id: uuid.UUID,
    payload: UnmatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:reconcile")),
) -> BankStatementLineResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    line = unmatch_statement_line(
        db,
        ctx=ctx,
        company=company,
        statement_line_id=statement_line_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return serialize_statement_line(line)


@router.get("/companies/{company_id}/banking/accounts/{bank_account_id}/brs", response_model=BankReconciliationStatementResponse)
def get_brs(
    company_id: uuid.UUID,
    bank_account_id: uuid.UUID,
    as_of_date: date = Query(...),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> BankReconciliationStatementResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_bank_reconciliation_statement(
        db, ctx=ctx, company=company, bank_account_id=bank_account_id, as_of_date=as_of_date
    )


@router.get("/companies/{company_id}/banking/cash-flow-analysis", response_model=CashFlowAnalysisResponse)
def cash_flow_analysis(
    company_id: uuid.UUID,
    from_date: date = Query(...),
    to_date: date = Query(...),
    db: Session = Depends(get_db),
    ctx: TenantContext = Depends(require_permission("banking:read")),
) -> CashFlowAnalysisResponse:
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return get_cash_flow_analysis(db, ctx=ctx, company=company, from_date=from_date, to_date=to_date)
