"""Company, context switching, and financial year API routes."""

import uuid

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.context import TenantContext, get_tenant_context, require_permission
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rbac import CompanyRole, OrgRole
from app.modules.auth.service import build_session_context_payload
from app.modules.companies.models import Branch, Company, CompanyMembership, FinancialYear
from app.modules.companies.schemas import (
    BranchCreateRequest,
    BranchResponse,
    CompanyCreateRequest,
    CompanyResponse,
    ContextSwitchRequest,
    FinancialYearCreateRequest,
    FinancialYearReopenRequest,
    FinancialYearResponse,
    FinancialYearStatusRequest,
)
from app.modules.companies.service import (
    create_company,
    create_financial_year,
    get_authorized_company,
    switch_session_context,
    transition_financial_year_status,
)

router = APIRouter(tags=["companies"])


def _to_company_response(company: Company, role: str) -> CompanyResponse:
    return CompanyResponse(
        id=company.id,
        organization_id=company.organization_id,
        name=company.name,
        code=company.code,
        legal_name=company.legal_name,
        country_code=company.country_code,
        base_currency=company.base_currency,
        timezone=company.timezone,
        accounting_method=company.accounting_method,
        books_beginning_from=company.books_beginning_from,
        tax_registration_id=company.tax_registration_id,
        pan=company.pan,
        state_code=company.state_code,
        is_active=company.is_active,
        role=role,
        created_at=company.created_at,
    )


def _to_fy_response(fy: FinancialYear) -> FinancialYearResponse:
    return FinancialYearResponse(
        id=fy.id,
        organization_id=fy.organization_id,
        company_id=fy.company_id,
        label=fy.label,
        start_date=fy.start_date,
        end_date=fy.end_date,
        status=fy.status,
        is_default=fy.is_default,
        closed_at=fy.closed_at,
        created_at=fy.created_at,
    )


@router.get("/companies", response_model=list[CompanyResponse])
def list_companies(
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[CompanyResponse]:
    """List companies in the active organization accessible to the caller."""
    org_role = OrgRole(ctx.org_membership.role)
    if org_role in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN):
        companies = list(
            db.scalars(
                select(Company)
                .where(
                    Company.organization_id == ctx.organization.id,
                    Company.is_active.is_(True),
                )
                .order_by(Company.name.asc())
            ).all()
        )
        memberships = {
            cm.company_id: cm.role
            for cm in db.scalars(
                select(CompanyMembership).where(
                    CompanyMembership.organization_id == ctx.organization.id,
                    CompanyMembership.user_id == ctx.user.id,
                    CompanyMembership.is_active.is_(True),
                )
            ).all()
        }
        return [
            _to_company_response(c, memberships.get(c.id, CompanyRole.COMPANY_ADMIN.value))
            for c in companies
        ]

    rows = db.execute(
        select(Company, CompanyMembership)
        .join(CompanyMembership, CompanyMembership.company_id == Company.id)
        .where(
            Company.organization_id == ctx.organization.id,
            Company.is_active.is_(True),
            CompanyMembership.user_id == ctx.user.id,
            CompanyMembership.is_active.is_(True),
        )
        .order_by(Company.name.asc())
    ).all()
    return [_to_company_response(company, mem.role) for company, mem in rows]


@router.post("/companies", response_model=CompanyResponse, status_code=status.HTTP_201_CREATED)
def create_company_endpoint(
    payload: CompanyCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("company:create")),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Create a new company in the active organization."""
    company, role = create_company(
        db,
        ctx=ctx,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_company_response(company, role)


@router.get("/companies/{company_id}", response_model=CompanyResponse)
def get_company_detail(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> CompanyResponse:
    """Get a single company strictly verified against the active organization."""
    company, role = get_authorized_company(db, ctx=ctx, company_id=company_id)
    return _to_company_response(company, role.value)


@router.post("/context/switch")
def switch_context(
    payload: ContextSwitchRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Switch active organization, company, or financial year on the session."""
    switch_session_context(
        db,
        ctx=ctx,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return build_session_context_payload(db, user=ctx.user, session=ctx.session)


@router.get("/companies/{company_id}/financial-years", response_model=list[FinancialYearResponse])
def list_financial_years(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[FinancialYearResponse]:
    """List financial years for an authorized company in the active organization."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(FinancialYear)
            .where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
            .order_by(FinancialYear.start_date.desc())
        ).all()
    )
    return [_to_fy_response(fy) for fy in rows]


@router.post(
    "/companies/{company_id}/financial-years",
    response_model=FinancialYearResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_financial_year_endpoint(
    company_id: uuid.UUID,
    payload: FinancialYearCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("fy:create")),
    db: Session = Depends(get_db),
) -> FinancialYearResponse:
    """Create a financial year for an authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    fy = create_financial_year(
        db,
        ctx=ctx,
        company=company,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_fy_response(fy)


@router.post(
    "/companies/{company_id}/financial-years/{fy_id}/status",
    response_model=FinancialYearResponse,
)
def update_financial_year_status(
    company_id: uuid.UUID,
    fy_id: uuid.UUID,
    payload: FinancialYearStatusRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("fy:close")),
    db: Session = Depends(get_db),
) -> FinancialYearResponse:
    """Transition financial year status (OPEN, LOCKED, CLOSED)."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="fy:close")
    fy = transition_financial_year_status(
        db,
        ctx=ctx,
        company=company,
        fy_id=fy_id,
        new_status=payload.status,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_fy_response(fy)


@router.post(
    "/companies/{company_id}/financial-years/{fy_id}/reopen",
    response_model=FinancialYearResponse,
)
def reopen_financial_year_endpoint(
    company_id: uuid.UUID,
    fy_id: uuid.UUID,
    payload: FinancialYearReopenRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("fy:reopen")),
    db: Session = Depends(get_db),
) -> FinancialYearResponse:
    """Explicitly reopen a locked or closed financial year with an audited reason."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id, permission="fy:reopen")
    fy = transition_financial_year_status(
        db,
        ctx=ctx,
        company=company,
        fy_id=fy_id,
        new_status=payload.status,
        reason=payload.reason,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
    return _to_fy_response(fy)


@router.get("/companies/{company_id}/branches", response_model=list[BranchResponse])
def list_branches_endpoint(
    company_id: uuid.UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> list[BranchResponse]:
    """List active and inactive branches for an authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    rows = list(
        db.scalars(
            select(Branch)
            .where(
                Branch.organization_id == ctx.organization.id,
                Branch.company_id == company.id,
            )
            .order_by(Branch.is_head_office.desc(), Branch.code.asc())
        ).all()
    )
    return [
        BranchResponse(
            id=b.id,
            organization_id=b.organization_id,
            company_id=b.company_id,
            code=b.code,
            name=b.name,
            state_code=b.state_code,
            is_head_office=b.is_head_office,
            is_active=b.is_active,
        )
        for b in rows
    ]


@router.post(
    "/companies/{company_id}/branches",
    response_model=BranchResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_branch_endpoint(
    company_id: uuid.UUID,
    payload: BranchCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("company:manage")),
    db: Session = Depends(get_db),
) -> BranchResponse:
    """Create a branch within an authorized company."""
    company, _ = get_authorized_company(db, ctx=ctx, company_id=company_id)
    existing = db.scalar(
        select(Branch.id).where(Branch.company_id == company.id, Branch.code == payload.code)
    )
    if existing is not None:
        raise AppError(
            code="DUPLICATE_BRANCH_CODE",
            message=f"Branch code '{payload.code}' already exists in this company.",
            status_code=status.HTTP_409_CONFLICT,
        )
    branch = Branch(
        organization_id=ctx.organization.id,
        company_id=company.id,
        code=payload.code,
        name=payload.name.strip(),
        state_code=payload.state_code.strip() if payload.state_code else None,
        is_head_office=payload.is_head_office,
        is_active=True,
    )
    db.add(branch)
    db.flush()
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="branch.created",
        entity_type="branch",
        entity_id=str(branch.id),
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
        metadata={"code": branch.code, "name": branch.name},
    )
    db.commit()
    db.refresh(branch)
    return BranchResponse(
        id=branch.id,
        organization_id=branch.organization_id,
        company_id=branch.company_id,
        code=branch.code,
        name=branch.name,
        state_code=branch.state_code,
        is_head_office=branch.is_head_office,
        is_active=branch.is_active,
    )
