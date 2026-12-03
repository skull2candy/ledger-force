"""FastAPI endpoints for Vouchers, General Ledger Posting, Reversals, and Trial Balance."""

import uuid
from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.audit.models import AuditLog
from app.modules.audit.router import AuditLogResponse
from app.modules.companies.service import get_authorized_company
from app.modules.ledger.models import Voucher
from app.modules.ledger.schemas import (
    JournalEntryResponse,
    TrialBalanceResponse,
    VoucherCreateRequest,
    VoucherLineResponse,
    VoucherPageResponse,
    VoucherPostRequest,
    VoucherResponse,
    VoucherReverseRequest,
    VoucherUpdateRequest,
)
from app.modules.ledger.service import (
    _load_voucher_full,
    approve_voucher,
    compute_trial_balance,
    create_draft_voucher,
    list_vouchers,
    post_voucher,
    reverse_voucher,
    update_draft_voucher,
    validate_voucher,
)
from app.modules.masters.models import CostCentre, Ledger

router = APIRouter(tags=["general-ledger"])


def _serialize_voucher(db: Session, voucher: Voucher) -> VoucherResponse:
    """Serialize a single voucher with lines and journal entries."""
    return _serialize_vouchers(db, [voucher])[0]


def _serialize_vouchers(db: Session, vouchers: list[Voucher]) -> list[VoucherResponse]:
    if not vouchers:
        return []
    ledger_ids = {l.ledger_id for v in vouchers for l in v.lines} | {
        je.ledger_id for v in vouchers for je in v.journal_entries
    }
    cc_ids = {l.cost_centre_id for v in vouchers for l in v.lines if l.cost_centre_id}
    ledgers_by_id = (
        {
            l.id: l
            for l in db.scalars(
                select(Ledger)
                .options(joinedload(Ledger.account_group))
                .where(Ledger.id.in_(ledger_ids))
            ).all()
        }
        if ledger_ids
        else {}
    )
    cc_by_id = (
        {
            c.id: c
            for c in db.scalars(select(CostCentre).where(CostCentre.id.in_(cc_ids))).all()
        }
        if cc_ids
        else {}
    )

    output: list[VoucherResponse] = []
    for v in vouchers:
        line_responses = []
        for line in v.lines:
            led = ledgers_by_id[line.ledger_id]
            cc = cc_by_id.get(line.cost_centre_id) if line.cost_centre_id else None
            line_responses.append(
                VoucherLineResponse(
                    id=line.id,
                    line_number=line.line_number,
                    ledger_id=line.ledger_id,
                    ledger_code=led.code,
                    ledger_name=led.name,
                    ledger_type=led.ledger_type,
                    classification=led.account_group.classification,
                    cost_centre_id=line.cost_centre_id,
                    cost_centre_name=cc.name if cc else None,
                    debit_amount=str(line.debit_amount),
                    credit_amount=str(line.credit_amount),
                    base_debit_amount=str(line.base_debit_amount),
                    base_credit_amount=str(line.base_credit_amount),
                    line_narration=line.line_narration,
                    party_reference=line.party_reference,
                )
            )

        je_responses = []
        for je in v.journal_entries:
            led = ledgers_by_id[je.ledger_id]
            je_responses.append(
                JournalEntryResponse(
                    id=je.id,
                    posting_batch_id=je.posting_batch_id,
                    voucher_id=je.voucher_id,
                    voucher_line_id=je.voucher_line_id,
                    ledger_id=je.ledger_id,
                    ledger_code=led.code,
                    ledger_name=led.name,
                    cost_centre_id=je.cost_centre_id,
                    entry_date=je.entry_date,
                    voucher_type=je.voucher_type,  # type: ignore[arg-type]
                    voucher_number=je.voucher_number,
                    currency_code=je.currency_code,
                    debit_amount=str(je.debit_amount),
                    credit_amount=str(je.credit_amount),
                    base_debit_amount=str(je.base_debit_amount),
                    base_credit_amount=str(je.base_credit_amount),
                    is_reversal=je.is_reversal,
                    created_at=je.created_at,
                )
            )

        output.append(
            VoucherResponse(
                id=v.id,
                organization_id=v.organization_id,
                company_id=v.company_id,
                financial_year_id=v.financial_year_id,
                branch_id=v.branch_id,
                voucher_type=v.voucher_type,  # type: ignore[arg-type]
                voucher_number=v.voucher_number,
                status=v.status,  # type: ignore[arg-type]
                voucher_date=v.voucher_date,
                posting_date=v.posting_date,
                currency_code=v.currency_code,
                exchange_rate=str(v.exchange_rate),
                reference_number=v.reference_number,
                reference_date=v.reference_date,
                narration=v.narration,
                total_debit=str(v.total_debit),
                total_credit=str(v.total_credit),
                is_balanced=v.is_balanced,
                is_reversal=v.is_reversal,
                reversed_voucher_id=v.reversed_voucher_id,
                reversal_voucher_id=v.reversal_voucher_id,
                reversal_reason=v.reversal_reason,
                validated_at=v.validated_at,
                approved_at=v.approved_at,
                posted_at=v.posted_at,
                reversed_at=v.reversed_at,
                version=v.version,
                lines=line_responses,
                journal_entries=je_responses,
                created_at=v.created_at,
                updated_at=v.updated_at,
            )
        )
    return output


@router.get("/companies/{company_id}/vouchers", response_model=VoucherPageResponse)
def list_vouchers_endpoint(
    company_id: uuid.UUID,
    search: str | None = Query(default=None),
    voucher_type: str | None = Query(default=None),
    voucher_status: str | None = Query(default=None, alias="status"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> VoucherPageResponse:
    """List company vouchers with filters and pagination."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows, total, total_pages = list_vouchers(
        db,
        ctx=ctx,
        company=company,
        search=search,
        voucher_type=voucher_type,
        voucher_status=voucher_status,
        financial_year_id=financial_year_id,
        page=page,
        page_size=page_size,
    )
    return VoucherPageResponse(
        items=_serialize_vouchers(db, rows),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.post(
    "/companies/{company_id}/vouchers",
    response_model=VoucherResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_voucher_endpoint(
    company_id: uuid.UUID,
    payload: VoucherCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Create a DRAFT voucher."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:post")
    voucher = create_draft_voucher(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.get("/companies/{company_id}/vouchers/{voucher_id}", response_model=VoucherResponse)
def get_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Fetch a single voucher with lines and posted journal entries."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    voucher = _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.patch("/companies/{company_id}/vouchers/{voucher_id}", response_model=VoucherResponse)
def update_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    payload: VoucherUpdateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Edit an unposted voucher."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:post")
    voucher = update_draft_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=voucher_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.post("/companies/{company_id}/vouchers/{voucher_id}/validate", response_model=VoucherResponse)
def validate_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Validate accounting invariants and transition voucher to VALIDATED."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:post")
    voucher = validate_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=voucher_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.post("/companies/{company_id}/vouchers/{voucher_id}/approve", response_model=VoucherResponse)
def approve_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    request: Request,
    ctx: TenantContext = Depends(require_permission("voucher:approve")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Approve a validated voucher prior to General Ledger posting."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:approve")
    voucher = approve_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=voucher_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.post("/companies/{company_id}/vouchers/{voucher_id}/post", response_model=VoucherResponse)
def post_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    request: Request,
    payload: VoucherPostRequest | None = None,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: TenantContext = Depends(require_permission("voucher:post")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Atomically post a voucher into General Ledger with idempotency and locked numbering."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:post")
    idem_key = idempotency_key_header or (payload.idempotency_key if payload else None)
    voucher = post_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=voucher_id,
        idempotency_key=idem_key,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [voucher])[0]


@router.post("/companies/{company_id}/vouchers/{voucher_id}/reverse", response_model=VoucherResponse)
def reverse_voucher_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    payload: VoucherReverseRequest,
    request: Request,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    ctx: TenantContext = Depends(require_permission("voucher:reverse")),
    db: Session = Depends(get_db),
) -> VoucherResponse:
    """Reverse a posted voucher via a documented mirror reversal voucher."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="voucher:reverse")
    idem_key = idempotency_key_header or payload.idempotency_key
    reversal = reverse_voucher(
        db,
        ctx=ctx,
        company=company,
        voucher_id=voucher_id,
        reason=payload.reason,
        reversal_date=payload.reversal_date,
        idempotency_key=idem_key,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _serialize_vouchers(db, [reversal])[0]


@router.get(
    "/companies/{company_id}/vouchers/{voucher_id}/audit-trail",
    response_model=list[AuditLogResponse],
)
def voucher_audit_trail_endpoint(
    company_id: uuid.UUID,
    voucher_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("voucher:read")),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return chronological immutable audit trail events for a single voucher."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    _load_voucher_full(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        voucher_id=voucher_id,
    )
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.organization_id == ctx.organization.id,
                AuditLog.company_id == company.id,
                AuditLog.entity_type == "voucher",
                AuditLog.entity_id == str(voucher_id),
            )
            .order_by(AuditLog.sequence_no.asc(), AuditLog.created_at.asc())
        ).all()
    )
    return [
        AuditLogResponse(
            id=row.id,
            organization_id=row.organization_id,
            company_id=row.company_id,
            actor_user_id=row.actor_user_id,
            actor_email=row.actor_email,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            request_id=row.request_id,
            ip_address=row.ip_address,
            metadata=row.event_metadata,
            sequence_no=row.sequence_no,
            prev_event_hash=row.prev_event_hash,
            event_hash=row.event_hash,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/companies/{company_id}/reports/trial-balance", response_model=TrialBalanceResponse)
def trial_balance_endpoint(
    company_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    from_date: date | None = Query(default=None),
    to_date: date | None = Query(default=None),
    branch_id: uuid.UUID | None = Query(default=None),
    cost_centre_id: uuid.UUID | None = Query(default=None),
    sort_by: str = Query(default="code"),
    sort_order: str = Query(default="asc"),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> TrialBalanceResponse:
    """Compute real-time Trial Balance combining opening balances and posted Journal Entries."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return compute_trial_balance(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
        from_date=from_date,
        to_date=to_date,
        branch_id=branch_id,
        cost_centre_id=cost_centre_id,
        sort_by=sort_by,
        sort_order=sort_order,
    )
