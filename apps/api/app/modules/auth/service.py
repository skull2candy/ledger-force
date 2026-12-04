"""Authentication, session management, and MFA domain service."""

import re
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import Settings
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.core.rbac import CompanyRole, OrgRole, resolve_effective_permissions
from app.core.security import (
    build_totp_uri,
    generate_opaque_token,
    generate_totp_secret,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
    verify_totp_code,
)
from app.modules.auth.models import MfaTotpDevice, User, UserSession
from app.modules.companies.models import Company, CompanyMembership, FinancialYear
from app.modules.tenants.models import (
    Organization,
    OrganizationInvitation,
    OrganizationMembership,
    OrganizationSettings,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return base[:60] or "org"


def _unique_org_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    candidate = base
    suffix = 1
    while db.scalar(select(Organization.id).where(Organization.slug == candidate)) is not None:
        suffix += 1
        candidate = f"{base[:52]}-{suffix}"
    return candidate


def _create_session_record(
    db: Session,
    *,
    user: User,
    settings: Settings,
    active_organization_id: uuid.UUID | None,
    active_company_id: uuid.UUID | None,
    active_financial_year_id: uuid.UUID | None,
    user_agent: str | None,
    ip_address: str | None,
    request_id: str | None,
) -> tuple[UserSession, str]:
    raw_token = generate_opaque_token(32)
    csrf_token = generate_opaque_token(24)
    now = utcnow()
    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_token, pepper=settings.secret_key),
        csrf_token=csrf_token,
        active_organization_id=active_organization_id,
        active_company_id=active_company_id,
        active_financial_year_id=active_financial_year_id,
        user_agent=user_agent[:512] if user_agent else None,
        ip_address=ip_address,
        last_seen_at=now,
        expires_at=now + timedelta(seconds=settings.session_ttl_seconds),
    )
    db.add(session)
    db.flush()

    if active_organization_id is not None:
        record_audit_event(
            db,
            organization_id=active_organization_id,
            company_id=active_company_id,
            actor_user_id=user.id,
            actor_email=user.email,
            action="auth.session.created",
            entity_type="user_session",
            entity_id=str(session.id),
            request_id=request_id,
            ip_address=ip_address,
        )
    return session, raw_token


def register_user_and_organization(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    organization_name: str,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
    request_id: str | None,
) -> tuple[User, Organization, UserSession, str]:
    """Atomically create a user, initial organization, owner membership, and session."""
    normalized_email = email.strip().lower()
    existing = db.scalar(select(User.id).where(User.email == normalized_email))
    if existing is not None:
        raise AppError(
            code="EMAIL_ALREADY_REGISTERED",
            message="An account with this email address already exists.",
            status_code=status.HTTP_409_CONFLICT,
        )

    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        last_login_at=utcnow(),
        last_login_ip=ip_address,
    )
    db.add(user)
    db.flush()

    org = Organization(
        name=organization_name.strip(),
        slug=_unique_org_slug(db, organization_name),
    )
    db.add(org)
    db.flush()

    db.add(OrganizationSettings(organization_id=org.id))

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=user.id,
        role=OrgRole.ORG_OWNER.value,
    )
    db.add(membership)

    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=user.id,
        actor_email=user.email,
        action="organization.created",
        entity_type="organization",
        entity_id=str(org.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"name": org.name, "slug": org.slug},
    )

    session, raw_token = _create_session_record(
        db,
        user=user,
        settings=settings,
        active_organization_id=org.id,
        active_company_id=None,
        active_financial_year_id=None,
        user_agent=user_agent,
        ip_address=ip_address,
        request_id=request_id,
    )
    db.commit()
    db.refresh(user)
    db.refresh(org)
    db.refresh(session)
    return user, org, session, raw_token


def _primary_org_id_for_user(db: Session, user_id: uuid.UUID) -> uuid.UUID | None:
    membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.user_id == user_id,
            OrganizationMembership.is_active.is_(True),
        )
        .order_by(OrganizationMembership.created_at.asc())
    )
    return membership.organization_id if membership else None


def _handle_failed_login(
    db: Session,
    *,
    user: User,
    reason: str,
    ip_address: str | None,
    request_id: str | None,
) -> None:
    user.failed_login_attempts += 1
    org_id = _primary_org_id_for_user(db, user.id)
    now = utcnow()
    if user.failed_login_attempts >= 5:
        user.locked_until = now + timedelta(minutes=15)
        if org_id is not None:
            record_audit_event(
                db,
                organization_id=org_id,
                actor_user_id=user.id,
                actor_email=user.email,
                action="auth.login.locked",
                entity_type="user",
                entity_id=str(user.id),
                request_id=request_id,
                ip_address=ip_address,
                metadata={
                    "reason": reason,
                    "failed_attempts": user.failed_login_attempts,
                    "locked_until": user.locked_until.isoformat(),
                },
            )
        db.commit()
        raise AppError(
            code="ACCOUNT_TEMPORARILY_LOCKED",
            message="Account is temporarily locked due to repeated failed login attempts.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if org_id is not None:
        record_audit_event(
            db,
            organization_id=org_id,
            actor_user_id=user.id,
            actor_email=user.email,
            action="auth.login.failed",
            entity_type="user",
            entity_id=str(user.id),
            request_id=request_id,
            ip_address=ip_address,
            metadata={"reason": reason, "failed_attempts": user.failed_login_attempts},
        )
    db.commit()


def authenticate_user(
    db: Session,
    *,
    email: str,
    password: str,
    totp_code: str | None,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
    request_id: str | None,
) -> tuple[User, UserSession, str]:
    """Authenticate credentials, verify lockout/MFA, and open a server-side session."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    now = utcnow()

    if user is not None and user.locked_until is not None:
        if _ensure_utc(user.locked_until) > now:
            org_id = _primary_org_id_for_user(db, user.id)
            if org_id is not None:
                record_audit_event(
                    db,
                    organization_id=org_id,
                    actor_user_id=user.id,
                    actor_email=user.email,
                    action="auth.login.locked",
                    entity_type="user",
                    entity_id=str(user.id),
                    request_id=request_id,
                    ip_address=ip_address,
                    metadata={"locked_until": user.locked_until.isoformat()},
                )
                db.commit()
            raise AppError(
                code="ACCOUNT_TEMPORARILY_LOCKED",
                message="Account is temporarily locked due to repeated failed login attempts.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        user.failed_login_attempts = 0
        user.locked_until = None

    if user is None:
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not verify_password(password, user.password_hash):
        _handle_failed_login(
            db,
            user=user,
            reason="invalid_password",
            ip_address=ip_address,
            request_id=request_id,
        )
        raise AppError(
            code="INVALID_CREDENTIALS",
            message="Invalid email or password.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    if not user.is_active:
        raise AppError(
            code="USER_DISABLED",
            message="This user account has been disabled.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    if user.mfa_enabled:
        device = db.scalar(select(MfaTotpDevice).where(MfaTotpDevice.user_id == user.id))
        if not totp_code:
            raise AppError(
                code="MFA_REQUIRED",
                message="Multi-factor authentication code is required.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )
        if device is None or not verify_totp_code(device.secret, totp_code):
            _handle_failed_login(
                db,
                user=user,
                reason="invalid_mfa",
                ip_address=ip_address,
                request_id=request_id,
            )
            raise AppError(
                code="MFA_INVALID",
                message="Invalid multi-factor authentication code.",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

    user.failed_login_attempts = 0
    user.locked_until = None
    user.last_login_at = now
    user.last_login_ip = ip_address

    org_membership = db.scalar(
        select(OrganizationMembership)
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
        .order_by(OrganizationMembership.created_at.asc())
    )
    active_org_id = org_membership.organization_id if org_membership else None
    active_company_id: uuid.UUID | None = None
    active_fy_id: uuid.UUID | None = None

    if org_membership is not None and active_org_id is not None:
        org_role = OrgRole(org_membership.role)
        if org_role in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN):
            company = db.scalar(
                select(Company)
                .where(Company.organization_id == active_org_id, Company.is_active.is_(True))
                .order_by(Company.created_at.asc())
            )
        else:
            company = db.scalar(
                select(Company)
                .join(CompanyMembership, CompanyMembership.company_id == Company.id)
                .where(
                    Company.organization_id == active_org_id,
                    Company.is_active.is_(True),
                    CompanyMembership.user_id == user.id,
                    CompanyMembership.is_active.is_(True),
                )
                .order_by(Company.created_at.asc())
            )
        if company is not None:
            active_company_id = company.id
            fy = db.scalar(
                select(FinancialYear)
                .where(
                    FinancialYear.organization_id == active_org_id,
                    FinancialYear.company_id == company.id,
                )
                .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
            )
            if fy is not None:
                active_fy_id = fy.id

    if active_org_id is not None:
        record_audit_event(
            db,
            organization_id=active_org_id,
            company_id=active_company_id,
            actor_user_id=user.id,
            actor_email=user.email,
            action="auth.login.succeeded",
            entity_type="user",
            entity_id=str(user.id),
            request_id=request_id,
            ip_address=ip_address,
        )

    session, raw_token = _create_session_record(
        db,
        user=user,
        settings=settings,
        active_organization_id=active_org_id,
        active_company_id=active_company_id,
        active_financial_year_id=active_fy_id,
        user_agent=user_agent,
        ip_address=ip_address,
        request_id=request_id,
    )
    db.commit()
    db.refresh(session)
    return user, session, raw_token


def build_session_context_payload(db: Session, *, user: User, session: UserSession) -> dict[str, object]:
    """Assemble full tenant, company, financial year, and permission context for the UI."""
    org_memberships = list(
        db.execute(
            select(Organization, OrganizationMembership)
            .join(
                OrganizationMembership,
                OrganizationMembership.organization_id == Organization.id,
            )
            .where(
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
            )
            .order_by(Organization.name.asc())
        ).all()
    )

    organizations = [
        {
            "id": str(org.id),
            "name": org.name,
            "slug": org.slug,
            "role": mem.role,
            "created_at": org.created_at.isoformat(),
        }
        for org, mem in org_memberships
    ]

    active_org_pair = next(
        ((org, mem) for org, mem in org_memberships if org.id == session.active_organization_id),
        org_memberships[0] if org_memberships else None,
    )

    if active_org_pair is None:
        return {
            "user": {
                "id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "is_active": user.is_active,
                "mfa_enabled": user.mfa_enabled,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
                "created_at": user.created_at.isoformat(),
            },
            "active_organization": None,
            "active_company": None,
            "active_financial_year": None,
            "permissions": [],
            "organizations": organizations,
            "companies": [],
            "financial_years": [],
        }

    active_org, active_org_mem = active_org_pair
    org_role = OrgRole(active_org_mem.role)

    if org_role in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN):
        company_rows = list(
            db.scalars(
                select(Company)
                .where(Company.organization_id == active_org.id, Company.is_active.is_(True))
                .order_by(Company.name.asc())
            ).all()
        )
        company_memberships_by_id = {
            cm.company_id: cm
            for cm in db.scalars(
                select(CompanyMembership).where(
                    CompanyMembership.organization_id == active_org.id,
                    CompanyMembership.user_id == user.id,
                    CompanyMembership.is_active.is_(True),
                )
            ).all()
        }
        companies_with_roles = [
            (
                comp,
                CompanyRole(company_memberships_by_id[comp.id].role)
                if comp.id in company_memberships_by_id
                else CompanyRole.COMPANY_ADMIN,
            )
            for comp in company_rows
        ]
    else:
        joined = list(
            db.execute(
                select(Company, CompanyMembership)
                .join(CompanyMembership, CompanyMembership.company_id == Company.id)
                .where(
                    Company.organization_id == active_org.id,
                    Company.is_active.is_(True),
                    CompanyMembership.user_id == user.id,
                    CompanyMembership.is_active.is_(True),
                )
                .order_by(Company.name.asc())
            ).all()
        )
        companies_with_roles = [(comp, CompanyRole(cm.role)) for comp, cm in joined]

    companies = [
        {
            "id": str(comp.id),
            "organization_id": str(comp.organization_id),
            "name": comp.name,
            "code": comp.code,
            "legal_name": comp.legal_name,
            "country_code": comp.country_code,
            "base_currency": comp.base_currency,
            "timezone": comp.timezone,
            "accounting_method": comp.accounting_method,
            "books_beginning_from": comp.books_beginning_from.isoformat(),
            "tax_registration_id": comp.tax_registration_id,
            "pan": comp.pan,
            "state_code": comp.state_code,
            "is_active": comp.is_active,
            "role": role.value,
            "created_at": comp.created_at.isoformat(),
        }
        for comp, role in companies_with_roles
    ]

    active_company_tuple = next(
        ((comp, role) for comp, role in companies_with_roles if comp.id == session.active_company_id),
        companies_with_roles[0] if companies_with_roles else None,
    )

    active_company_dict = None
    active_company_role: CompanyRole | None = None
    financial_years: list[dict[str, object]] = []
    active_fy_dict = None

    if active_company_tuple is not None:
        active_comp, active_company_role = active_company_tuple
        active_company_dict = next(c for c in companies if c["id"] == str(active_comp.id))

        fy_rows = list(
            db.scalars(
                select(FinancialYear)
                .where(
                    FinancialYear.organization_id == active_org.id,
                    FinancialYear.company_id == active_comp.id,
                )
                .order_by(FinancialYear.start_date.desc())
            ).all()
        )
        financial_years = [
            {
                "id": str(fy.id),
                "organization_id": str(fy.organization_id),
                "company_id": str(fy.company_id),
                "label": fy.label,
                "start_date": fy.start_date.isoformat(),
                "end_date": fy.end_date.isoformat(),
                "status": fy.status,
                "is_default": fy.is_default,
                "closed_at": fy.closed_at.isoformat() if fy.closed_at else None,
                "created_at": fy.created_at.isoformat(),
            }
            for fy in fy_rows
        ]
        active_fy_dict = next(
            (fy for fy in financial_years if fy["id"] == str(session.active_financial_year_id)),
            next((fy for fy in financial_years if fy["is_default"]), financial_years[0] if financial_years else None),
        )

    permissions = sorted(resolve_effective_permissions(org_role, active_company_role))

    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "is_active": user.is_active,
            "mfa_enabled": user.mfa_enabled,
            "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            "created_at": user.created_at.isoformat(),
        },
        "active_organization": next(o for o in organizations if o["id"] == str(active_org.id)),
        "active_company": active_company_dict,
        "active_financial_year": active_fy_dict,
        "permissions": permissions,
        "organizations": organizations,
        "companies": companies,
        "financial_years": financial_years,
    }


def begin_totp_setup(db: Session, *, user: User) -> tuple[str, str]:
    """Create or replace an unverified TOTP secret for the user."""
    secret = generate_totp_secret()
    device = db.scalar(select(MfaTotpDevice).where(MfaTotpDevice.user_id == user.id))
    if device is None:
        device = MfaTotpDevice(user_id=user.id, secret=secret, verified_at=None)
        db.add(device)
    else:
        device.secret = secret
        device.verified_at = None
    db.commit()
    return secret, build_totp_uri(secret, email=user.email)


def verify_and_enable_totp(db: Session, *, user: User, code: str) -> None:
    """Verify TOTP code and enable MFA on the user account."""
    device = db.scalar(select(MfaTotpDevice).where(MfaTotpDevice.user_id == user.id))
    if device is None or not verify_totp_code(device.secret, code):
        raise AppError(
            code="MFA_INVALID",
            message="Verification code is invalid.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    device.verified_at = utcnow()
    user.mfa_enabled = True
    org_id = _primary_org_id_for_user(db, user.id)
    if org_id is not None:
        record_audit_event(
            db,
            organization_id=org_id,
            actor_user_id=user.id,
            actor_email=user.email,
            action="auth.mfa.enabled",
            entity_type="user",
            entity_id=str(user.id),
        )
    db.commit()


def accept_organization_invitation(
    db: Session,
    *,
    token: str,
    full_name: str | None,
    password: str | None,
    totp_code: str | None,
    current_user: User | None,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
    request_id: str | None,
) -> tuple[User, UserSession, str]:
    """Validate an organization invitation token, onboard/attach user, and start a session."""
    digest = hash_token(token.strip(), pepper=settings.secret_key)
    invitation = db.scalar(
        select(OrganizationInvitation).where(OrganizationInvitation.token_hash == digest)
    )
    if invitation is None:
        raise AppError(
            code="INVITATION_INVALID",
            message="Invitation token is invalid.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if invitation.revoked_at is not None or invitation.status == "REVOKED":
        raise AppError(
            code="INVITATION_REVOKED",
            message="This invitation has been revoked.",
            status_code=status.HTTP_410_GONE,
        )
    if invitation.accepted_at is not None or invitation.status == "ACCEPTED":
        raise AppError(
            code="INVITATION_ALREADY_ACCEPTED",
            message="This invitation has already been accepted.",
            status_code=status.HTTP_409_CONFLICT,
        )
    now = utcnow()
    if _ensure_utc(invitation.expires_at) <= now:
        invitation.status = "EXPIRED"
        db.commit()
        raise AppError(
            code="INVITATION_EXPIRED",
            message="This invitation has expired.",
            status_code=status.HTTP_410_GONE,
        )

    organization = db.get(Organization, invitation.organization_id)
    if organization is None or not organization.is_active:
        raise AppError(
            code="ORGANIZATION_INACTIVE",
            message="Organization for this invitation is inactive.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    org_settings = db.scalar(
        select(OrganizationSettings).where(OrganizationSettings.organization_id == organization.id)
    )
    if org_settings is None:
        org_settings = OrganizationSettings(organization_id=organization.id)
        db.add(org_settings)
        db.flush()

    invited_email = invitation.email.strip().lower()
    user = db.scalar(select(User).where(User.email == invited_email))

    existing_membership = None
    if user is not None:
        existing_membership = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == organization.id,
                OrganizationMembership.user_id == user.id,
            )
        )
        if existing_membership is not None and existing_membership.is_active:
            raise AppError(
                code="MEMBERSHIP_EXISTS",
                message="User is already an active member of this organization.",
                status_code=status.HTTP_409_CONFLICT,
            )

    active_member_count = int(
        db.scalar(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == organization.id,
                OrganizationMembership.is_active.is_(True),
            )
        )
        or 0
    )
    if active_member_count >= org_settings.max_users:
        raise AppError(
            code="ORG_USER_LIMIT_REACHED",
            message=f"Organization user quota ({org_settings.max_users}) has been reached.",
            status_code=status.HTTP_409_CONFLICT,
        )

    if user is None:
        if not full_name or not full_name.strip() or not password:
            raise AppError(
                code="REGISTRATION_DETAILS_REQUIRED",
                message="Full name and password are required to activate a new account.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        user = User(
            email=invited_email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            last_login_at=now,
            last_login_ip=ip_address,
        )
        db.add(user)
        db.flush()
    else:
        if not user.is_active:
            raise AppError(
                code="USER_DISABLED",
                message="This user account has been disabled.",
                status_code=status.HTTP_403_FORBIDDEN,
            )
        signed_in_as_invitee = current_user is not None and current_user.id == user.id
        if not signed_in_as_invitee:
            if not password or not verify_password(password, user.password_hash):
                raise AppError(
                    code="INVALID_CREDENTIALS",
                    message="Existing accounts must verify their current password to accept an invitation.",
                    status_code=status.HTTP_401_UNAUTHORIZED,
                )
            if user.mfa_enabled:
                device = db.scalar(select(MfaTotpDevice).where(MfaTotpDevice.user_id == user.id))
                if not totp_code:
                    raise AppError(
                        code="MFA_REQUIRED",
                        message="Multi-factor authentication code is required.",
                        status_code=status.HTTP_401_UNAUTHORIZED,
                    )
                if device is None or not verify_totp_code(device.secret, totp_code):
                    raise AppError(
                        code="MFA_INVALID",
                        message="Invalid multi-factor authentication code.",
                        status_code=status.HTTP_401_UNAUTHORIZED,
                    )
        user.last_login_at = now
        user.last_login_ip = ip_address

    if existing_membership is not None:
        existing_membership.is_active = True
        existing_membership.role = invitation.role
    else:
        db.add(
            OrganizationMembership(
                organization_id=organization.id,
                user_id=user.id,
                role=invitation.role,
                is_active=True,
            )
        )

    invitation.status = "ACCEPTED"
    invitation.accepted_at = now
    invitation.accepted_by_user_id = user.id

    active_company_id: uuid.UUID | None = None
    active_fy_id: uuid.UUID | None = None
    if OrgRole(invitation.role) in (OrgRole.ORG_OWNER, OrgRole.ORG_ADMIN):
        company = db.scalar(
            select(Company)
            .where(Company.organization_id == organization.id, Company.is_active.is_(True))
            .order_by(Company.created_at.asc())
        )
        if company is not None:
            active_company_id = company.id
            fy = db.scalar(
                select(FinancialYear)
                .where(
                    FinancialYear.organization_id == organization.id,
                    FinancialYear.company_id == company.id,
                )
                .order_by(FinancialYear.is_default.desc(), FinancialYear.start_date.desc())
            )
            if fy is not None:
                active_fy_id = fy.id

    record_audit_event(
        db,
        organization_id=organization.id,
        actor_user_id=user.id,
        actor_email=user.email,
        action="organization.invitation.accepted",
        entity_type="organization_invitation",
        entity_id=str(invitation.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"email": user.email, "role": invitation.role},
    )

    session, raw_token = _create_session_record(
        db,
        user=user,
        settings=settings,
        active_organization_id=organization.id,
        active_company_id=active_company_id,
        active_financial_year_id=active_fy_id,
        user_agent=user_agent,
        ip_address=ip_address,
        request_id=request_id,
    )
    db.commit()
    db.refresh(user)
    db.refresh(session)
    return user, session, raw_token
