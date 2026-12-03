"""Authentication, CSRF verification, and tenant/company context dependencies."""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError
from app.core.rbac import CompanyRole, OrgRole, resolve_effective_permissions
from app.core.security import constant_time_equals, hash_token
from app.modules.auth.models import User, UserSession
from app.modules.companies.models import Company, CompanyMembership, FinancialYear
from app.modules.tenants.models import (
    Organization,
    OrganizationMembership,
    OrganizationSettings,
)

SAFE_HTTP_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


@dataclass(slots=True)
class AuthContext:
    """Authenticated user and active server-side session."""

    user: User
    session: UserSession


@dataclass(slots=True)
class TenantContext:
    """Verified multi-tenant request context scoped to organization and optional company."""

    user: User
    session: UserSession
    organization: Organization
    org_membership: OrganizationMembership
    company: Company | None
    company_membership: CompanyMembership | None
    financial_year: FinancialYear | None
    permissions: set[str]


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthContext:
    """Authenticate request via HttpOnly session cookie and verify CSRF on mutations."""
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise AppError(
            code="UNAUTHENTICATED",
            message="Authentication required.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    token_digest = hash_token(raw_token, pepper=settings.secret_key)
    session = db.scalar(select(UserSession).where(UserSession.token_hash == token_digest))
    now = utcnow()
    if (
        session is None
        or session.revoked_at is not None
        or _ensure_utc(session.expires_at) <= now
    ):
        raise AppError(
            code="SESSION_EXPIRED",
            message="Session is invalid or expired.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if request.method.upper() not in SAFE_HTTP_METHODS:
        csrf_header = request.headers.get("X-CSRF-Token", "")
        if not csrf_header or not constant_time_equals(csrf_header, session.csrf_token):
            raise AppError(
                code="CSRF_INVALID",
                message="Invalid or missing CSRF token.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise AppError(
            code="USER_DISABLED",
            message="User account is inactive.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if (now - _ensure_utc(session.last_seen_at)).total_seconds() >= 60:
        session.last_seen_at = now
        db.commit()
    return AuthContext(user=user, session=session)


def resolve_user_company_role(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    user_id: uuid.UUID,
    org_role: OrgRole,
) -> tuple[CompanyMembership | None, CompanyRole | None]:
    """Resolve explicit company membership or fallback org-admin capability."""
    membership = db.scalar(
        select(CompanyMembership).where(
            CompanyMembership.organization_id == organization_id,
            CompanyMembership.company_id == company_id,
            CompanyMembership.user_id == user_id,
            CompanyMembership.is_active.is_(True),
        )
    )
    if membership is not None:
        return membership, CompanyRole(membership.role)
    if org_role in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN):
        return None, CompanyRole.COMPANY_ADMIN
    return None, None


def get_tenant_context(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> TenantContext:
    """Resolve and verify active organization, active company, and RBAC permissions."""
    org_id = auth.session.active_organization_id
    if org_id is None:
        first_membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.user_id == auth.user.id,
                OrganizationMembership.is_active.is_(True),
            )
        )
        if first_membership is None:
            raise AppError(
                code="NO_ACTIVE_ORGANIZATION",
                message="No active organization found for this user.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        org_id = first_membership.organization_id
        auth.session.active_organization_id = org_id
        db.commit()

    org_membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org_id,
            OrganizationMembership.user_id == auth.user.id,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if org_membership is None:
        raise AppError(
            code="TENANT_ACCESS_DENIED",
            message="You do not have access to the active organization.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    organization = db.get(Organization, org_id)
    if organization is None or not organization.is_active:
        raise AppError(
            code="ORGANIZATION_INACTIVE",
            message="Active organization is unavailable.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_organization_id', :org_id, true)"),
            {"org_id": str(organization.id)},
        )

    org_role = OrgRole(org_membership.role)
    company: Company | None = None
    company_membership: CompanyMembership | None = None
    company_role: CompanyRole | None = None
    financial_year: FinancialYear | None = None

    if auth.session.active_company_id is not None:
        candidate = db.scalar(
            select(Company).where(
                Company.id == auth.session.active_company_id,
                Company.organization_id == organization.id,
                Company.is_active.is_(True),
            )
        )
        if candidate is not None:
            company_membership, company_role = resolve_user_company_role(
                db,
                organization_id=organization.id,
                company_id=candidate.id,
                user_id=auth.user.id,
                org_role=org_role,
            )
            if company_role is not None:
                company = candidate

    if company is not None and auth.session.active_financial_year_id is not None:
        financial_year = db.scalar(
            select(FinancialYear).where(
                FinancialYear.id == auth.session.active_financial_year_id,
                FinancialYear.organization_id == organization.id,
                FinancialYear.company_id == company.id,
            )
        )

    if (
        org_role in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN)
        or company_role == CompanyRole.COMPANY_ADMIN
    ) and not auth.user.mfa_enabled:
        org_settings = db.scalar(
            select(OrganizationSettings).where(
                OrganizationSettings.organization_id == organization.id
            )
        )
        if org_settings is not None and org_settings.require_mfa_for_admins:
            raise AppError(
                code="MFA_ENROLLMENT_REQUIRED",
                message="Organization policy requires MFA for administrator accounts. Enable TOTP MFA first.",
                status_code=status.HTTP_403_FORBIDDEN,
            )

    permissions = resolve_effective_permissions(org_role, company_role)
    return TenantContext(
        user=auth.user,
        session=auth.session,
        organization=organization,
        org_membership=org_membership,
        company=company,
        company_membership=company_membership,
        financial_year=financial_year,
        permissions=permissions,
    )


def require_permission(permission: str) -> Callable[[TenantContext], TenantContext]:
    """Return a FastAPI dependency that enforces a specific RBAC permission."""

    def _dependency(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
        if permission not in ctx.permissions:
            raise AppError(
                code="FORBIDDEN",
                message=f"Missing required permission: {permission}",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return ctx

    return _dependency
