"""FastAPI endpoints for Accounting Masters (Account Groups, Ledgers, Opening Balances, Cost Centres)."""

import uuid
from decimal import Decimal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.core.exceptions import AppError
from app.modules.companies.service import get_authorized_company
from app.modules.masters.models import (
    AccountGroup,
    CostCategory,
    CostCentre,
    Ledger,
    LedgerOpeningBalance,
)
from app.modules.masters.schemas import (
    AccountGroupCreateRequest,
    AccountGroupResponse,
    AccountGroupUpdateRequest,
    CostCategoryCreateRequest,
    CostCategoryResponse,
    CostCentreCreateRequest,
    CostCentreResponse,
    CostCentreUpdateRequest,
    LedgerCreateRequest,
    LedgerImportRequest,
    LedgerImportResponse,
    LedgerPageResponse,
    LedgerResponse,
    LedgerStatusRequest,
    LedgerUpdateRequest,
    OpeningBalanceMigrationRequest,
    OpeningBalanceMigrationResponse,
    OpeningBalanceResponse,
    OpeningBalanceTotalsResponse,
)
from app.modules.masters.service import (
    create_account_group,
    create_cost_category,
    create_cost_centre,
    create_ledger,
    export_ledgers_csv,
    import_ledgers,
    list_account_groups,
    list_ledgers,
    migrate_opening_balances,
    seed_default_account_groups,
    transition_ledger_status,
    update_account_group,
    update_cost_centre,
    update_ledger,
)

router = APIRouter(tags=["accounting-masters"])


def _to_group_response(group: AccountGroup) -> AccountGroupResponse:
    return AccountGroupResponse(
        id=group.id,
        organization_id=group.organization_id,
        company_id=group.company_id,
        parent_id=group.parent_id,
        code=group.code,
        name=group.name,
        classification=group.classification,  # type: ignore[arg-type]
        nature=group.nature,  # type: ignore[arg-type]
        affects_gross_profit=group.affects_gross_profit,
        is_system=group.is_system,
        is_active=group.is_active,
        sort_order=group.sort_order,
        created_at=group.created_at,
        updated_at=group.updated_at,
    )


def _to_ob_response(ob: LedgerOpeningBalance | None) -> OpeningBalanceResponse | None:
    if ob is None:
        return None
    return OpeningBalanceResponse(
        id=ob.id,
        financial_year_id=ob.financial_year_id,
        ledger_id=ob.ledger_id,
        amount=str(Decimal(ob.amount).quantize(Decimal("0.0001"))),
        direction=ob.direction,  # type: ignore[arg-type]
        source=ob.source,
        migrated_from_fy_id=ob.migrated_from_fy_id,
        effective_date=ob.effective_date,
    )


def _to_ledger_response(ledger: Ledger, ob: LedgerOpeningBalance | None) -> LedgerResponse:
    return LedgerResponse(
        id=ledger.id,
        organization_id=ledger.organization_id,
        company_id=ledger.company_id,
        account_group_id=ledger.account_group_id,
        account_group_code=ledger.account_group.code,
        account_group_name=ledger.account_group.name,
        classification=ledger.account_group.classification,  # type: ignore[arg-type]
        code=ledger.code,
        name=ledger.name,
        ledger_type=ledger.ledger_type,  # type: ignore[arg-type]
        status=ledger.status,  # type: ignore[arg-type]
        is_active=ledger.is_active,
        currency_code=ledger.currency_code,
        allow_cost_centre=ledger.allow_cost_centre,
        maintain_bill_by_bill=ledger.maintain_bill_by_bill,
        credit_limit=str(ledger.credit_limit) if ledger.credit_limit is not None else None,
        credit_days=ledger.credit_days,
        tax_registration_id=ledger.tax_registration_id,
        pan=ledger.pan,
        bank_account_number=ledger.bank_account_number,
        bank_ifsc=ledger.bank_ifsc,
        bank_name=ledger.bank_name,
        tax_category=ledger.tax_category,
        tax_rate=str(ledger.tax_rate) if ledger.tax_rate is not None else None,
        notes=ledger.notes,
        version=ledger.version,
        opening_balance=_to_ob_response(ob),
        created_at=ledger.created_at,
        updated_at=ledger.updated_at,
    )


@router.get(
    "/companies/{company_id}/account-groups",
    response_model=list[AccountGroupResponse],
)
def get_account_groups(
    company_id: uuid.UUID,
    classification: str | None = Query(default=None),
    include_inactive: bool = Query(default=True),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[AccountGroupResponse]:
    """List hierarchical account groups for an authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    groups = list_account_groups(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        classification=classification,
        include_inactive=include_inactive,
    )
    return [_to_group_response(g) for g in groups]


@router.post("/companies/{company_id}/account-groups/seed-defaults")
def seed_account_groups_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Idempotently provision standard Chart of Accounts groups for a company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    created_count = seed_default_account_groups(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )
    db.commit()
    return {"created_count": created_count}


@router.post(
    "/companies/{company_id}/account-groups",
    response_model=AccountGroupResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_account_group_endpoint(
    company_id: uuid.UUID,
    payload: AccountGroupCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> AccountGroupResponse:
    """Create a custom account group or subgroup."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    group = create_account_group(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_group_response(group)


@router.patch(
    "/companies/{company_id}/account-groups/{group_id}",
    response_model=AccountGroupResponse,
)
def update_account_group_endpoint(
    company_id: uuid.UUID,
    group_id: uuid.UUID,
    payload: AccountGroupUpdateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> AccountGroupResponse:
    """Controlled update of an account group."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    group = update_account_group(
        db,
        ctx=ctx,
        company=company,
        group_id=group_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_group_response(group)


@router.get("/companies/{company_id}/ledgers", response_model=LedgerPageResponse)
def list_ledgers_endpoint(
    company_id: uuid.UUID,
    search: str | None = Query(default=None),
    classification: str | None = Query(default=None),
    ledger_type: str | None = Query(default=None),
    account_group_id: uuid.UUID | None = Query(default=None),
    ledger_status: str | None = Query(default=None, alias="status"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    sort_by: str = Query(default="code"),
    sort_order: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=500),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> LedgerPageResponse:
    """Search, filter, sort, and paginate company ledgers with opening balance totals."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    result = list_ledgers(
        db,
        ctx=ctx,
        company=company,
        search=search,
        classification=classification,
        ledger_type=ledger_type,
        account_group_id=account_group_id,
        ledger_status=ledger_status,
        financial_year_id=financial_year_id,
        sort_by=sort_by,
        sort_order=sort_order,
        page=page,
        page_size=page_size,
    )
    diff = (result.total_debit - result.total_credit).quantize(Decimal("0.0001"))
    return LedgerPageResponse(
        items=[_to_ledger_response(ledger, ob) for ledger, ob in result.items],
        total=result.total,
        page=result.page,
        page_size=result.page_size,
        total_pages=result.total_pages,
        summary=OpeningBalanceTotalsResponse(
            financial_year_id=result.financial_year_id,
            total_debit=str(result.total_debit),
            total_credit=str(result.total_credit),
            difference=str(abs(diff)),
            is_balanced=(diff == Decimal("0.0000")),
        ),
    )


@router.get("/companies/{company_id}/ledgers/export", response_model=None)
def export_ledgers_endpoint(
    company_id: uuid.UUID,
    format: str = Query(default="csv", pattern="^(csv|json)$"),
    financial_year_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> Response | list[LedgerResponse]:
    """Export company ledgers and opening balances as CSV or JSON."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    if format == "json":
        result = list_ledgers(
            db,
            ctx=ctx,
            company=company,
            financial_year_id=financial_year_id,
            page=1,
            page_size=5000,
        )
        return [_to_ledger_response(ledger, ob) for ledger, ob in result.items]

    csv_data = export_ledgers_csv(
        db,
        ctx=ctx,
        company=company,
        financial_year_id=financial_year_id,
    )
    return Response(
        content=csv_data,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{company.code.lower()}_ledgers.csv"'
        },
    )


@router.post("/companies/{company_id}/ledgers/import", response_model=LedgerImportResponse)
def import_ledgers_endpoint(
    company_id: uuid.UUID,
    payload: LedgerImportRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> LedgerImportResponse:
    """Validate and optionally commit bulk ledger imports atomically."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return import_ledgers(
        db,
        ctx=ctx,
        company=company,
        dry_run=payload.dry_run,
        financial_year_id=payload.financial_year_id,
        csv_content=payload.csv_content,
        rows=payload.rows,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post(
    "/companies/{company_id}/ledgers",
    response_model=LedgerResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_ledger_endpoint(
    company_id: uuid.UUID,
    payload: LedgerCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> LedgerResponse:
    """Create a company-specific ledger master."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    ledger, ob = create_ledger(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_ledger_response(ledger, ob)


@router.get("/companies/{company_id}/ledgers/{ledger_id}", response_model=LedgerResponse)
def get_ledger_detail(
    company_id: uuid.UUID,
    ledger_id: uuid.UUID,
    financial_year_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> LedgerResponse:
    """Fetch a single ledger strictly within the authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    ledger = db.scalar(
        select(Ledger)
        .options(joinedload(Ledger.account_group))
        .where(
            Ledger.id == ledger_id,
            Ledger.organization_id == ctx.organization.id,
            Ledger.company_id == company.id,
        )
    )
    if ledger is None:
        raise AppError(
            code="LEDGER_NOT_FOUND",
            message="Ledger not found in this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    target_fy_id = financial_year_id or (ctx.financial_year.id if ctx.financial_year else None)
    ob = None
    if target_fy_id is not None:
        ob = db.scalar(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.financial_year_id == target_fy_id,
                LedgerOpeningBalance.ledger_id == ledger.id,
            )
        )
    return _to_ledger_response(ledger, ob)


@router.patch("/companies/{company_id}/ledgers/{ledger_id}", response_model=LedgerResponse)
def update_ledger_endpoint(
    company_id: uuid.UUID,
    ledger_id: uuid.UUID,
    payload: LedgerUpdateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> LedgerResponse:
    """Controlled edit of a ledger master."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    ledger, ob = update_ledger(
        db,
        ctx=ctx,
        company=company,
        ledger_id=ledger_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_ledger_response(ledger, ob)


@router.post("/companies/{company_id}/ledgers/{ledger_id}/status", response_model=LedgerResponse)
def update_ledger_status_endpoint(
    company_id: uuid.UUID,
    ledger_id: uuid.UUID,
    payload: LedgerStatusRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> LedgerResponse:
    """Activate, deactivate, or archive a ledger master."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    ledger = transition_ledger_status(
        db,
        ctx=ctx,
        company=company,
        ledger_id=ledger_id,
        new_status=payload.status,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    ob = None
    if ctx.financial_year is not None:
        ob = db.scalar(
            select(LedgerOpeningBalance).where(
                LedgerOpeningBalance.financial_year_id == ctx.financial_year.id,
                LedgerOpeningBalance.ledger_id == ledger.id,
            )
        )
    return _to_ledger_response(ledger, ob)


@router.post(
    "/companies/{company_id}/financial-years/{target_fy_id}/migrate-opening-balances",
    response_model=OpeningBalanceMigrationResponse,
)
def migrate_opening_balances_endpoint(
    company_id: uuid.UUID,
    target_fy_id: uuid.UUID,
    payload: OpeningBalanceMigrationRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> OpeningBalanceMigrationResponse:
    """Migrate opening balances from a prior financial year to an OPEN target financial year."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return migrate_opening_balances(
        db,
        ctx=ctx,
        company=company,
        target_fy_id=target_fy_id,
        source_fy_id=payload.source_financial_year_id,
        overwrite_existing=payload.overwrite_existing,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/companies/{company_id}/cost-categories", response_model=list[CostCategoryResponse])
def list_cost_categories_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[CostCategoryResponse]:
    """List cost categories belonging strictly to the authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(CostCategory)
            .where(
                CostCategory.organization_id == ctx.organization.id,
                CostCategory.company_id == company.id,
            )
            .order_by(CostCategory.name.asc())
        ).all()
    )
    return [
        CostCategoryResponse(
            id=r.id,
            organization_id=r.organization_id,
            company_id=r.company_id,
            code=r.code,
            name=r.name,
            allocate_revenue=r.allocate_revenue,
            allocate_non_revenue=r.allocate_non_revenue,
            is_active=r.is_active,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.post(
    "/companies/{company_id}/cost-categories",
    response_model=CostCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_cost_category_endpoint(
    company_id: uuid.UUID,
    payload: CostCategoryCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> CostCategoryResponse:
    """Create a cost category."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    cat = create_cost_category(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return CostCategoryResponse(
        id=cat.id,
        organization_id=cat.organization_id,
        company_id=cat.company_id,
        code=cat.code,
        name=cat.name,
        allocate_revenue=cat.allocate_revenue,
        allocate_non_revenue=cat.allocate_non_revenue,
        is_active=cat.is_active,
        created_at=cat.created_at,
        updated_at=cat.updated_at,
    )


@router.get("/companies/{company_id}/cost-centres", response_model=list[CostCentreResponse])
def list_cost_centres_endpoint(
    company_id: uuid.UUID,
    category_id: uuid.UUID | None = Query(default=None),
    ctx: TenantContext = Depends(require_permission("ledger:read")),
    db: Session = Depends(get_db),
) -> list[CostCentreResponse]:
    """List hierarchical cost centres for an authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    stmt = (
        select(CostCentre)
        .options(joinedload(CostCentre.category))
        .where(
            CostCentre.organization_id == ctx.organization.id,
            CostCentre.company_id == company.id,
        )
    )
    if category_id is not None:
        stmt = stmt.where(CostCentre.category_id == category_id)
    rows = list(db.scalars(stmt.order_by(CostCentre.code.asc())).all())
    return [
        CostCentreResponse(
            id=r.id,
            organization_id=r.organization_id,
            company_id=r.company_id,
            category_id=r.category_id,
            category_name=r.category.name,
            parent_id=r.parent_id,
            code=r.code,
            name=r.name,
            is_active=r.is_active,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.post(
    "/companies/{company_id}/cost-centres",
    response_model=CostCentreResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_cost_centre_endpoint(
    company_id: uuid.UUID,
    payload: CostCentreCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> CostCentreResponse:
    """Create a cost centre."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    cc = create_cost_centre(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    category = db.get(CostCategory, cc.category_id)
    return CostCentreResponse(
        id=cc.id,
        organization_id=cc.organization_id,
        company_id=cc.company_id,
        category_id=cc.category_id,
        category_name=category.name if category else "",
        parent_id=cc.parent_id,
        code=cc.code,
        name=cc.name,
        is_active=cc.is_active,
        created_at=cc.created_at,
        updated_at=cc.updated_at,
    )


@router.patch(
    "/companies/{company_id}/cost-centres/{cost_centre_id}",
    response_model=CostCentreResponse,
)
def update_cost_centre_endpoint(
    company_id: uuid.UUID,
    cost_centre_id: uuid.UUID,
    payload: CostCentreUpdateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("ledger:write")),
    db: Session = Depends(get_db),
) -> CostCentreResponse:
    """Update cost centre name or active status."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    cc = update_cost_centre(
        db,
        ctx=ctx,
        company=company,
        cost_centre_id=cost_centre_id,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return CostCentreResponse(
        id=cc.id,
        organization_id=cc.organization_id,
        company_id=cc.company_id,
        category_id=cc.category_id,
        category_name=cc.category.name,
        parent_id=cc.parent_id,
        code=cc.code,
        name=cc.name,
        is_active=cc.is_active,
        created_at=cc.created_at,
        updated_at=cc.updated_at,
    )
