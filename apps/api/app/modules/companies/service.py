"""Company, context-switching, and financial-year domain services."""

import uuid

from fastapi import status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.context import TenantContext, resolve_user_company_role
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.core.rbac import CompanyRole, OrgRole, resolve_effective_permissions
from app.modules.companies.models import Company, CompanyMembership, FinancialYear
from app.modules.companies.schemas import (
    CompanyCreateRequest,
    ContextSwitchRequest,
    FinancialYearCreateRequest,
)
from app.modules.tenants.models import (
    Organization,
    OrganizationMembership,
    OrganizationSettings,
)


def get_authorized_company(
    db: Session,
    *,
    ctx: TenantContext,
    company_id: uuid.UUID,
    permission: str | None = None,
) -> tuple[Company, CompanyRole]:
    """Fetch a company strictly inside the active organization and verify user access."""
    company = db.scalar(
        select(Company).where(
            Company.id == company_id,
            Company.organization_id == ctx.organization.id,
            Company.is_active.is_(True),
        )
    )
    if company is None:
        raise AppError(
            code="COMPANY_NOT_FOUND",
            message="Company not found in the active organization.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    _, company_role = resolve_user_company_role(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        user_id=ctx.user.id,
        org_role=OrgRole(ctx.org_membership.role),
    )
    if company_role is None:
        raise AppError(
            code="COMPANY_ACCESS_DENIED",
            message="You do not have access to this company.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    if permission and permission not in resolve_effective_permissions(
        OrgRole(ctx.org_membership.role), company_role
    ):
        raise AppError(
            code="FORBIDDEN",
            message=f"Missing required permission for this company: {permission}",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    return company, company_role


def lock_financial_year(
    db: Session, *, company: Company, financial_year_id: uuid.UUID
) -> FinancialYear:
    """Read the current period state while holding its row lock through the transaction."""
    fy = db.scalar(
        select(FinancialYear)
        .where(
            FinancialYear.id == financial_year_id,
            FinancialYear.organization_id == company.organization_id,
            FinancialYear.company_id == company.id,
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if fy is None:
        raise AppError(
            code="FINANCIAL_YEAR_NOT_FOUND",
            message="Financial year not found for this company.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    return fy


def create_company(
    db: Session,
    *,
    ctx: TenantContext,
    payload: CompanyCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> tuple[Company, str]:
    """Create a company within the active organization and select it on the session."""
    org_settings = db.scalar(
        select(OrganizationSettings).where(
            OrganizationSettings.organization_id == ctx.organization.id
        )
    )
    if org_settings is not None:
        active_companies = int(
            db.scalar(
                select(func.count(Company.id)).where(
                    Company.organization_id == ctx.organization.id,
                    Company.is_active.is_(True),
                )
            )
            or 0
        )
        if active_companies >= org_settings.max_companies:
            raise AppError(
                code="COMPANY_QUOTA_EXCEEDED",
                message=(
                    f"Organization subscription limit of {org_settings.max_companies} "
                    "active companies has been reached."
                ),
                status_code=status.HTTP_409_CONFLICT,
            )

    existing = db.scalar(
        select(Company.id).where(
            Company.organization_id == ctx.organization.id,
            Company.code == payload.code,
        )
    )
    if existing is not None:
        raise AppError(
            code="COMPANY_CODE_EXISTS",
            message=f"A company with code '{payload.code}' already exists in this organization.",
            status_code=status.HTTP_409_CONFLICT,
        )

    company = Company(
        organization_id=ctx.organization.id,
        name=payload.name.strip(),
        code=payload.code,
        legal_name=payload.legal_name.strip() if payload.legal_name else None,
        country_code=payload.country_code,
        base_currency=payload.base_currency,
        timezone=payload.timezone.strip(),
        accounting_method=payload.accounting_method,
        books_beginning_from=payload.books_beginning_from,
        tax_registration_id=(
            payload.tax_registration_id.strip().upper()
            if payload.tax_registration_id
            else None
        ),
        pan=payload.pan.strip().upper() if payload.pan else None,
        state_code=payload.state_code.strip() if payload.state_code else None,
    )
    db.add(company)
    db.flush()

    membership = CompanyMembership(
        organization_id=ctx.organization.id,
        company_id=company.id,
        user_id=ctx.user.id,
        role=CompanyRole.COMPANY_ADMIN.value,
    )
    db.add(membership)

    from app.modules.masters.service import seed_default_account_groups
    from app.modules.reports.service import seed_default_report_mappings

    seeded_groups = seed_default_account_groups(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )
    seed_default_report_mappings(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
    )

    ctx.session.active_company_id = company.id
    ctx.session.active_financial_year_id = None

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="company.created",
        entity_type="company",
        entity_id=str(company.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "name": company.name,
            "code": company.code,
            "base_currency": company.base_currency,
            "timezone": company.timezone,
            "seeded_account_groups": seeded_groups,
        },
    )
    db.commit()
    db.refresh(company)
    return company, membership.role


def switch_session_context(
    db: Session,
    *,
    ctx: TenantContext,
    payload: ContextSwitchRequest,
    request_id: str | None,
    ip_address: str | None,
) -> None:
    """Validate membership boundaries and update active org/company/FY on the session."""
    target_org_id = payload.organization_id or ctx.organization.id

    org_membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == target_org_id,
            OrganizationMembership.user_id == ctx.user.id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if org_membership is None:
        raise AppError(
            code="TENANT_ACCESS_DENIED",
            message="Organization not found or access denied.",
            status_code=status.HTTP_403_FORBIDDEN,
        )
    org = db.get(Organization, target_org_id)
    if org is None or not org.is_active:
        raise AppError(
            code="ORGANIZATION_INACTIVE",
            message="Organization is unavailable.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    org_role = OrgRole(org_membership.role)
    target_company_id = payload.company_id
    target_fy_id = payload.financial_year_id

    if target_company_id is None and target_org_id == ctx.organization.id and ctx.company is not None:
        target_company_id = ctx.company.id

    if target_company_id is not None:
        company = db.scalar(
            select(Company).where(
                Company.id == target_company_id,
                Company.organization_id == target_org_id,
                Company.is_active.is_(True),
            )
        )
        if company is None:
            raise AppError(
                code="COMPANY_NOT_FOUND",
                message="Company does not belong to the selected organization.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        _, company_role = resolve_user_company_role(
            db,
            organization_id=target_org_id,
            company_id=company.id,
            user_id=ctx.user.id,
            org_role=org_role,
        )
        if company_role is None:
            raise AppError(
                code="COMPANY_ACCESS_DENIED",
                message="You do not have permission to access the selected company.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if target_fy_id is not None:
            fy = db.scalar(
                select(FinancialYear).where(
                    FinancialYear.id == target_fy_id,
                    FinancialYear.organization_id == target_org_id,
                    FinancialYear.company_id == company.id,
                )
            )
            if fy is None:
                raise AppError(
                    code="FINANCIAL_YEAR_NOT_FOUND",
                    message="Financial year does not belong to the selected company.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
        else:
            default_fy = db.scalar(
                select(FinancialYear)
                .where(
                    FinancialYear.organization_id == target_org_id,
                    FinancialYear.company_id == company.id,
                )
                .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
            )
            target_fy_id = default_fy.id if default_fy is not None else None
    else:
        target_fy_id = None

    ctx.session.active_organization_id = target_org_id
    ctx.session.active_company_id = target_company_id
    ctx.session.active_financial_year_id = target_fy_id

    record_audit_event(
        db,
        organization_id=target_org_id,
        company_id=target_company_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="session.context.switched",
        entity_type="user_session",
        entity_id=str(ctx.session.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "organization_id": str(target_org_id),
            "company_id": str(target_company_id) if target_company_id else None,
            "financial_year_id": str(target_fy_id) if target_fy_id else None,
        },
    )
    db.commit()


def create_financial_year(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    payload: FinancialYearCreateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> FinancialYear:
    """Create a non-overlapping financial year inside a tenant-scoped company."""
    label = payload.label.strip()
    existing_label = db.scalar(
        select(FinancialYear.id).where(
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
            FinancialYear.label == label,
        )
    )
    if existing_label is not None:
        raise AppError(
            code="FINANCIAL_YEAR_LABEL_EXISTS",
            message=f"Financial year '{label}' already exists for this company.",
            status_code=status.HTTP_409_CONFLICT,
        )

    overlap = db.scalar(
        select(FinancialYear).where(
            FinancialYear.organization_id == ctx.organization.id,
            FinancialYear.company_id == company.id,
            FinancialYear.start_date <= payload.end_date,
            FinancialYear.end_date >= payload.start_date,
        )
    )
    if overlap is not None:
        raise AppError(
            code="FINANCIAL_YEAR_OVERLAP",
            message=f"Date range overlaps with existing financial year '{overlap.label}'.",
            status_code=status.HTTP_409_CONFLICT,
        )

    has_existing = (
        db.scalar(
            select(FinancialYear.id).where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
        )
        is not None
    )
    make_default = payload.is_default or not has_existing

    if make_default:
        db.execute(
            update(FinancialYear)
            .where(
                FinancialYear.organization_id == ctx.organization.id,
                FinancialYear.company_id == company.id,
            )
            .values(is_default=False)
        )

    fy = FinancialYear(
        organization_id=ctx.organization.id,
        company_id=company.id,
        label=label,
        start_date=payload.start_date,
        end_date=payload.end_date,
        status="OPEN",
        is_default=make_default,
    )
    db.add(fy)
    db.flush()

    if ctx.session.active_company_id == company.id and make_default:
        ctx.session.active_financial_year_id = fy.id

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="financial_year.created",
        entity_type="financial_year",
        entity_id=str(fy.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "label": fy.label,
            "start_date": fy.start_date.isoformat(),
            "end_date": fy.end_date.isoformat(),
            "is_default": fy.is_default,
        },
    )
    db.commit()
    db.refresh(fy)
    return fy


def transition_financial_year_status(
    db: Session,
    *,
    ctx: TenantContext,
    company: Company,
    fy_id: uuid.UUID,
    new_status: str,
    reason: str | None = None,
    request_id: str | None,
    ip_address: str | None,
) -> FinancialYear:
    """Apply controlled status transition (OPEN <-> LOCKED -> CLOSED / audited reopen)."""
    fy = lock_financial_year(db, company=company, financial_year_id=fy_id)

    is_reopen = (fy.status == "CLOSED" and new_status != "CLOSED") or (
        fy.status == "LOCKED" and new_status == "OPEN"
    )
    if fy.status == "CLOSED" and new_status != "CLOSED":
        if "fy:reopen" not in ctx.permissions:
            raise AppError(
                code="FORBIDDEN",
                message="Missing required permission: fy:reopen",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        if not reason or len(reason.strip()) < 5:
            raise AppError(
                code="FINANCIAL_YEAR_ALREADY_CLOSED",
                message="Closed financial years cannot be reopened silently; provide a formal adjustment reason.",
                status_code=status.HTTP_409_CONFLICT,
            )
    elif is_reopen and "fy:reopen" not in ctx.permissions:
        raise AppError(
            code="FORBIDDEN",
            message="Missing required permission: fy:reopen",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    previous_status = fy.status
    fy.status = new_status
    if new_status == "CLOSED":
        fy.closed_at = utcnow()
        fy.closed_by_user_id = ctx.user.id
    elif previous_status == "CLOSED":
        fy.closed_at = None
        fy.closed_by_user_id = None

    metadata: dict[str, object] = {
        "from": previous_status,
        "to": new_status,
        "label": fy.label,
    }
    if reason and reason.strip():
        metadata["reason"] = reason.strip()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        company_id=company.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="financial_year.reopened" if (previous_status == "CLOSED" and is_reopen) else "financial_year.status_changed",
        entity_type="financial_year",
        entity_id=str(fy.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata=metadata,
    )
    db.commit()
    db.refresh(fy)
    return fy
