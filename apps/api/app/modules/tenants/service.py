"""Organization governance, invitations, quota enforcement, export, and retention service."""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event, verify_organization_audit_chain
from app.core.config import Settings
from app.core.context import TenantContext
from app.core.database import utcnow
from app.core.exceptions import AppError
from app.core.rbac import OrgRole
from app.core.security import generate_opaque_token, hash_token
from app.modules.auth.models import User, UserSession
from app.modules.companies.models import Company, CompanyMembership
from app.modules.tenants.models import (
    OrganizationInvitation,
    OrganizationMembership,
    OrganizationSettings,
)
from app.modules.tenants.schemas import (
    OrganizationExportResponse,
    OrganizationInvitationCreateRequest,
    OrganizationInvitationResponse,
    OrganizationSettingsResponse,
    OrganizationSettingsUpdateRequest,
    RetentionCleanupResponse,
)


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def get_or_create_organization_settings(
    db: Session,
    organization_id: uuid.UUID,
) -> OrganizationSettings:
    """Return governance/subscription settings for an organization, creating defaults if missing."""
    settings_row = db.scalar(
        select(OrganizationSettings).where(
            OrganizationSettings.organization_id == organization_id
        )
    )
    if settings_row is None:
        settings_row = OrganizationSettings(organization_id=organization_id)
        db.add(settings_row)
        db.flush()
    return settings_row


def serialize_organization_settings(
    db: Session,
    organization_id: uuid.UUID,
) -> OrganizationSettingsResponse:
    """Serialize organization settings with live company, user, and pending invitation usage."""
    settings_row = get_or_create_organization_settings(db, organization_id)
    now = utcnow()
    active_companies = int(
        db.scalar(
            select(func.count(Company.id)).where(
                Company.organization_id == organization_id,
                Company.is_active.is_(True),
            )
        )
        or 0
    )
    active_users = int(
        db.scalar(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.is_active.is_(True),
            )
        )
        or 0
    )
    pending_invites = int(
        db.scalar(
            select(func.count(OrganizationInvitation.id)).where(
                OrganizationInvitation.organization_id == organization_id,
                OrganizationInvitation.status == "PENDING",
                OrganizationInvitation.revoked_at.is_(None),
                OrganizationInvitation.expires_at > now,
            )
        )
        or 0
    )
    return OrganizationSettingsResponse(
        organization_id=organization_id,
        plan_tier=settings_row.plan_tier,
        subscription_status=settings_row.subscription_status,
        max_companies=settings_row.max_companies,
        max_users=settings_row.max_users,
        active_companies_count=active_companies,
        active_users_count=active_users,
        pending_invitations_count=pending_invites,
        require_mfa_for_admins=settings_row.require_mfa_for_admins,
        require_maker_checker_vouchers=settings_row.require_maker_checker_vouchers,
        maker_checker_threshold=settings_row.maker_checker_threshold,
        data_retention_days=settings_row.data_retention_days,
        session_idle_timeout_minutes=settings_row.session_idle_timeout_minutes,
        billing_email=settings_row.billing_email,
        updated_at=settings_row.updated_at,
    )


def update_organization_settings(
    db: Session,
    *,
    ctx: TenantContext,
    payload: OrganizationSettingsUpdateRequest,
    request_id: str | None,
    ip_address: str | None,
) -> OrganizationSettingsResponse:
    """Update organization governance and quota controls with safety guards."""
    settings_row = get_or_create_organization_settings(db, ctx.organization.id)

    if payload.require_mfa_for_admins is True and not ctx.user.mfa_enabled:
        raise AppError(
            code="MFA_REQUIRED_FOR_POLICY",
            message="Enable TOTP MFA on your own administrator account before enforcing admin MFA.",
            status_code=status.HTTP_409_CONFLICT,
        )

    changes: dict[str, object] = {}
    for field in (
        "plan_tier",
        "subscription_status",
        "max_companies",
        "max_users",
        "require_mfa_for_admins",
        "require_maker_checker_vouchers",
        "maker_checker_threshold",
        "data_retention_days",
        "session_idle_timeout_minutes",
        "billing_email",
    ):
        value = getattr(payload, field)
        if value is not None:
            setattr(settings_row, field, value)
            changes[field] = str(value) if field == "maker_checker_threshold" else value

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.settings.updated",
        entity_type="organization_settings",
        entity_id=str(settings_row.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"updated_fields": changes},
    )
    db.commit()
    db.refresh(settings_row)
    return serialize_organization_settings(db, ctx.organization.id)


def create_organization_invitation(
    db: Session,
    *,
    ctx: TenantContext,
    payload: OrganizationInvitationCreateRequest,
    app_settings: Settings,
    request_id: str | None,
    ip_address: str | None,
) -> OrganizationInvitationResponse:
    """Create a token-hashed onboarding invitation honoring user quota and RBAC rules."""
    if payload.role == OrgRole.ORG_OWNER and ctx.org_membership.role != OrgRole.ORG_OWNER.value:
        raise AppError(
            code="PRIVILEGE_ESCALATION_DENIED",
            message="Only an organization owner can invite another organization owner.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    normalized_email = payload.email.strip().lower()
    existing_member = db.scalar(
        select(OrganizationMembership)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == ctx.organization.id,
            User.email == normalized_email,
            OrganizationMembership.is_active.is_(True),
        )
    )
    if existing_member is not None:
        raise AppError(
            code="MEMBERSHIP_EXISTS",
            message="User is already an active member of this organization.",
            status_code=status.HTTP_409_CONFLICT,
        )

    org_settings = get_or_create_organization_settings(db, ctx.organization.id)
    now = utcnow()
    active_users = int(
        db.scalar(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == ctx.organization.id,
                OrganizationMembership.is_active.is_(True),
            )
        )
        or 0
    )
    pending_invites = int(
        db.scalar(
            select(func.count(OrganizationInvitation.id)).where(
                OrganizationInvitation.organization_id == ctx.organization.id,
                OrganizationInvitation.status == "PENDING",
                OrganizationInvitation.revoked_at.is_(None),
                OrganizationInvitation.expires_at > now,
            )
        )
        or 0
    )
    if active_users + pending_invites >= org_settings.max_users:
        raise AppError(
            code="ORG_USER_LIMIT_REACHED",
            message=f"Organization user quota ({org_settings.max_users}) has been reached.",
            status_code=status.HTTP_409_CONFLICT,
        )

    raw_token = generate_opaque_token(32)
    invitation = OrganizationInvitation(
        organization_id=ctx.organization.id,
        email=normalized_email,
        role=payload.role.value,
        token_hash=hash_token(raw_token, pepper=app_settings.secret_key),
        invited_by_user_id=ctx.user.id,
        expires_at=now + timedelta(hours=payload.expires_in_hours),
        status="PENDING",
    )
    db.add(invitation)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.invitation.created",
        entity_type="organization_invitation",
        entity_id=str(invitation.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"email": normalized_email, "role": payload.role.value},
    )
    db.commit()
    db.refresh(invitation)
    return OrganizationInvitationResponse(
        id=invitation.id,
        organization_id=invitation.organization_id,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        revoked_at=invitation.revoked_at,
        created_at=invitation.created_at,
        invitation_token=raw_token,
    )


def list_organization_invitations(
    db: Session,
    *,
    organization_id: uuid.UUID,
) -> list[OrganizationInvitationResponse]:
    """List invitations for the active organization without exposing token secrets."""
    rows = list(
        db.scalars(
            select(OrganizationInvitation)
            .where(OrganizationInvitation.organization_id == organization_id)
            .order_by(OrganizationInvitation.created_at.desc())
        ).all()
    )
    now = utcnow()
    responses: list[OrganizationInvitationResponse] = []
    for row in rows:
        effective_status = row.status
        if row.status == "PENDING" and _ensure_utc(row.expires_at) <= now:
            effective_status = "EXPIRED"
        responses.append(
            OrganizationInvitationResponse(
                id=row.id,
                organization_id=row.organization_id,
                email=row.email,
                role=row.role,
                status=effective_status,
                expires_at=row.expires_at,
                accepted_at=row.accepted_at,
                revoked_at=row.revoked_at,
                created_at=row.created_at,
                invitation_token=None,
            )
        )
    return responses


def revoke_organization_invitation(
    db: Session,
    *,
    ctx: TenantContext,
    invitation_id: uuid.UUID,
    request_id: str | None,
    ip_address: str | None,
) -> OrganizationInvitationResponse:
    """Revoke a pending organization invitation."""
    invitation = db.scalar(
        select(OrganizationInvitation).where(
            OrganizationInvitation.id == invitation_id,
            OrganizationInvitation.organization_id == ctx.organization.id,
        )
    )
    if invitation is None:
        raise AppError(
            code="INVITATION_NOT_FOUND",
            message="Invitation not found in active organization.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    if invitation.accepted_at is not None or invitation.status == "ACCEPTED":
        raise AppError(
            code="INVITATION_ALREADY_ACCEPTED",
            message="Accepted invitations cannot be revoked.",
            status_code=status.HTTP_409_CONFLICT,
        )

    invitation.revoked_at = utcnow()
    invitation.status = "REVOKED"
    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.invitation.revoked",
        entity_type="organization_invitation",
        entity_id=str(invitation.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={"email": invitation.email},
    )
    db.commit()
    db.refresh(invitation)
    return OrganizationInvitationResponse(
        id=invitation.id,
        organization_id=invitation.organization_id,
        email=invitation.email,
        role=invitation.role,
        status=invitation.status,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        revoked_at=invitation.revoked_at,
        created_at=invitation.created_at,
        invitation_token=None,
    )


def remove_organization_member(
    db: Session,
    *,
    ctx: TenantContext,
    membership_id: uuid.UUID,
    anonymize_user: bool,
    request_id: str | None,
    ip_address: str | None,
) -> dict[str, object]:
    """Deactivate an organization member, revoke tenant sessions, and optionally anonymize orphaned PII."""
    membership = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == ctx.organization.id,
        )
    )
    if membership is None:
        raise AppError(
            code="MEMBERSHIP_NOT_FOUND",
            message="Organization membership not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    if (
        membership.role == OrgRole.ORG_OWNER.value
        and ctx.org_membership.role != OrgRole.ORG_OWNER.value
    ):
        raise AppError(
            code="PRIVILEGE_ESCALATION_DENIED",
            message="Only an organization owner can remove an organization owner.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if membership.role == OrgRole.ORG_OWNER.value and membership.is_active:
        owner_count = int(
            db.scalar(
                select(func.count(OrganizationMembership.id)).where(
                    OrganizationMembership.organization_id == ctx.organization.id,
                    OrganizationMembership.role == OrgRole.ORG_OWNER.value,
                    OrganizationMembership.is_active.is_(True),
                )
            )
            or 0
        )
        if owner_count <= 1:
            raise AppError(
                code="LAST_ORG_OWNER_REQUIRED",
                message="An organization must retain at least one active owner.",
                status_code=status.HTTP_409_CONFLICT,
            )

    target_user = db.get(User, membership.user_id)
    now = utcnow()
    membership.is_active = False

    company_memberships = list(
        db.scalars(
            select(CompanyMembership).where(
                CompanyMembership.organization_id == ctx.organization.id,
                CompanyMembership.user_id == membership.user_id,
                CompanyMembership.is_active.is_(True),
            )
        ).all()
    )
    for cm in company_memberships:
        cm.is_active = False

    sessions_revoked = 0
    user_sessions = list(
        db.scalars(
            select(UserSession).where(
                UserSession.user_id == membership.user_id,
                UserSession.active_organization_id == ctx.organization.id,
                UserSession.revoked_at.is_(None),
            )
        ).all()
    )
    for sess in user_sessions:
        sess.revoked_at = now
        sess.active_organization_id = None
        sess.active_company_id = None
        sess.active_financial_year_id = None
        sessions_revoked += 1

    anonymized = False
    if anonymize_user and target_user is not None:
        other_active = int(
            db.scalar(
                select(func.count(OrganizationMembership.id)).where(
                    OrganizationMembership.user_id == target_user.id,
                    OrganizationMembership.id != membership.id,
                    OrganizationMembership.is_active.is_(True),
                )
            )
            or 0
        )
        if other_active == 0:
            target_user.email = f"anonymized-{target_user.id}@redacted.local"
            target_user.full_name = "Removed User"
            target_user.is_active = False
            target_user.anonymized_at = now
            anonymized = True

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.member.removed",
        entity_type="organization_membership",
        entity_id=str(membership.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "target_user_id": str(membership.user_id),
            "sessions_revoked": sessions_revoked,
            "anonymized": anonymized,
        },
    )
    db.commit()
    return {
        "removed": True,
        "membership_id": str(membership.id),
        "sessions_revoked": sessions_revoked,
        "anonymized": anonymized,
    }


def export_organization_data(
    db: Session,
    *,
    ctx: TenantContext,
    request_id: str | None,
    ip_address: str | None,
) -> OrganizationExportResponse:
    """Export organization metadata, members, companies, settings, and audit integrity proof."""
    settings_summary = serialize_organization_settings(db, ctx.organization.id)
    member_rows = db.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == ctx.organization.id)
        .order_by(User.email.asc())
    ).all()
    company_rows = list(
        db.scalars(
            select(Company)
            .where(Company.organization_id == ctx.organization.id)
            .order_by(Company.name.asc())
        ).all()
    )

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.data.exported",
        entity_type="organization",
        entity_id=str(ctx.organization.id),
        request_id=request_id,
        ip_address=ip_address,
    )
    db.commit()
    integrity = verify_organization_audit_chain(db, ctx.organization.id)
    integrity["organization_id"] = str(integrity["organization_id"])

    return OrganizationExportResponse(
        exported_at=utcnow(),
        organization={
            "id": str(ctx.organization.id),
            "name": ctx.organization.name,
            "slug": ctx.organization.slug,
            "is_active": ctx.organization.is_active,
            "created_at": ctx.organization.created_at.isoformat(),
        },
        settings=settings_summary.model_dump(mode="json"),
        members=[
            {
                "membership_id": str(mem.id),
                "user_id": str(user.id),
                "email": user.email,
                "full_name": user.full_name,
                "role": mem.role,
                "is_active": mem.is_active,
                "mfa_enabled": user.mfa_enabled,
                "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
            }
            for mem, user in member_rows
        ],
        companies=[
            {
                "id": str(comp.id),
                "code": comp.code,
                "name": comp.name,
                "legal_name": comp.legal_name,
                "country_code": comp.country_code,
                "base_currency": comp.base_currency,
                "is_active": comp.is_active,
            }
            for comp in company_rows
        ],
        audit_integrity=integrity,
    )


def run_retention_cleanup(
    db: Session,
    *,
    ctx: TenantContext,
    request_id: str | None,
    ip_address: str | None,
) -> RetentionCleanupResponse:
    """Purge expired tenant sessions and mark stale pending invites while preserving ledger/audit history."""
    org_settings = get_or_create_organization_settings(db, ctx.organization.id)
    now = utcnow()

    expired_sessions = db.execute(
        delete(UserSession).where(
            UserSession.active_organization_id == ctx.organization.id,
            UserSession.id != ctx.session.id,
            (UserSession.expires_at <= now) | (UserSession.revoked_at.is_not(None)),
        )
    )
    purged_count = int(getattr(expired_sessions, "rowcount", 0) or 0)

    stale_invites = list(
        db.scalars(
            select(OrganizationInvitation).where(
                OrganizationInvitation.organization_id == ctx.organization.id,
                OrganizationInvitation.status == "PENDING",
                OrganizationInvitation.expires_at <= now,
            )
        ).all()
    )
    for inv in stale_invites:
        inv.status = "EXPIRED"

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.retention.executed",
        entity_type="organization",
        entity_id=str(ctx.organization.id),
        request_id=request_id,
        ip_address=ip_address,
        metadata={
            "retention_days": org_settings.data_retention_days,
            "expired_sessions_purged": purged_count,
            "expired_invitations_marked": len(stale_invites),
        },
    )
    db.commit()
    return RetentionCleanupResponse(
        executed_at=now,
        retention_days=org_settings.data_retention_days,
        expired_sessions_purged=purged_count,
        expired_invitations_marked=len(stale_invites),
        accounting_and_audit_records_preserved=True,
    )
