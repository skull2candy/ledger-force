"""Organization and membership endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.context import AuthContext, TenantContext, get_auth_context, require_permission
from app.core.database import get_db
from app.core.exceptions import AppError
from app.core.rbac import OrgRole
from app.modules.auth.models import User
from app.modules.auth.service import _unique_org_slug, build_session_context_payload
from app.modules.tenants.models import (
    Organization,
    OrganizationMembership,
    OrganizationSettings,
)
from app.modules.tenants.schemas import (
    OrganizationCreateRequest,
    OrganizationExportResponse,
    OrganizationInvitationCreateRequest,
    OrganizationInvitationResponse,
    OrganizationMemberAddRequest,
    OrganizationMemberResponse,
    OrganizationResponse,
    OrganizationSettingsResponse,
    OrganizationSettingsUpdateRequest,
    RetentionCleanupResponse,
)
from app.modules.tenants.service import (
    create_organization_invitation,
    export_organization_data,
    list_organization_invitations,
    remove_organization_member,
    revoke_organization_invitation,
    run_retention_cleanup,
    serialize_organization_settings,
    update_organization_settings,
)

router = APIRouter(prefix="/organizations", tags=["organizations"])


@router.get("", response_model=list[OrganizationResponse])
def list_organizations(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    """List all active organizations the authenticated user belongs to."""
    rows = db.execute(
        select(Organization, OrganizationMembership)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(
            OrganizationMembership.user_id == auth.user.id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
        .order_by(Organization.name.asc())
    ).all()
    return [
        OrganizationResponse(
            id=org.id,
            name=org.name,
            slug=org.slug,
            role=membership.role,
            created_at=org.created_at,
        )
        for org, membership in rows
    ]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_organization(
    payload: OrganizationCreateRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Create a new organization, assign owner role, and switch active context to it."""
    org = Organization(
        name=payload.name.strip(),
        slug=_unique_org_slug(db, payload.name),
    )
    db.add(org)
    db.flush()

    db.add(OrganizationSettings(organization_id=org.id))

    membership = OrganizationMembership(
        organization_id=org.id,
        user_id=auth.user.id,
        role=OrgRole.ORG_OWNER.value,
    )
    db.add(membership)

    auth.session.active_organization_id = org.id
    auth.session.active_company_id = None
    auth.session.active_financial_year_id = None

    record_audit_event(
        db,
        organization_id=org.id,
        actor_user_id=auth.user.id,
        actor_email=auth.user.email,
        action="organization.created",
        entity_type="organization",
        entity_id=str(org.id),
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
        metadata={"name": org.name, "slug": org.slug},
    )
    db.commit()
    return build_session_context_payload(db, user=auth.user, session=auth.session)


@router.get("/current/members", response_model=list[OrganizationMemberResponse])
def list_current_organization_members(
    ctx: TenantContext = Depends(require_permission("org:read")),
    db: Session = Depends(get_db),
) -> list[OrganizationMemberResponse]:
    """List members belonging strictly to the active organization."""
    rows = db.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(OrganizationMembership.organization_id == ctx.organization.id)
        .order_by(User.full_name.asc())
    ).all()
    return [
        OrganizationMemberResponse(
            membership_id=membership.id,
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=membership.role,
            is_active=membership.is_active,
            created_at=membership.created_at,
        )
        for membership, user in rows
    ]


@router.post(
    "/current/members",
    response_model=OrganizationMemberResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_organization_member(
    payload: OrganizationMemberAddRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:members:manage")),
    db: Session = Depends(get_db),
) -> OrganizationMemberResponse:
    """Add an existing user to the active organization with least-privilege checks."""
    if payload.role == OrgRole.ORG_OWNER and ctx.org_membership.role != OrgRole.ORG_OWNER.value:
        raise AppError(
            code="PRIVILEGE_ESCALATION_DENIED",
            message="Only an organization owner can assign the owner role.",
            status_code=status.HTTP_403_FORBIDDEN,
        )

    target_user = db.scalar(select(User).where(User.email == payload.email.strip().lower()))
    if target_user is None:
        raise AppError(
            code="USER_NOT_FOUND",
            message="No registered user found with that email address.",
            status_code=status.HTTP_404_NOT_FOUND,
        )

    existing = db.scalar(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == ctx.organization.id,
            OrganizationMembership.user_id == target_user.id,
        )
    )
    if existing is not None:
        raise AppError(
            code="MEMBERSHIP_EXISTS",
            message="User is already a member of this organization.",
            status_code=status.HTTP_409_CONFLICT,
        )

    membership = OrganizationMembership(
        organization_id=ctx.organization.id,
        user_id=target_user.id,
        role=payload.role.value,
    )
    db.add(membership)
    db.flush()

    record_audit_event(
        db,
        organization_id=ctx.organization.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        action="organization.member.added",
        entity_type="organization_membership",
        entity_id=str(membership.id),
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
        metadata={"target_email": target_user.email, "role": payload.role.value},
    )
    db.commit()
    db.refresh(membership)
    return OrganizationMemberResponse(
        membership_id=membership.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.delete("/current/members/{membership_id}")
def delete_organization_member(
    membership_id: uuid.UUID,
    request: Request,
    anonymize_user: bool = Query(default=False),
    ctx: TenantContext = Depends(require_permission("org:members:manage")),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Deactivate an organization member and revoke their sessions cleanly."""
    return remove_organization_member(
        db,
        ctx=ctx,
        membership_id=membership_id,
        anonymize_user=anonymize_user,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/current/settings", response_model=OrganizationSettingsResponse)
def get_organization_settings(
    ctx: TenantContext = Depends(require_permission("org:read")),
    db: Session = Depends(get_db),
) -> OrganizationSettingsResponse:
    """Return governance policies and plan quota metrics for the active organization."""
    response = serialize_organization_settings(db, ctx.organization.id)
    db.commit()
    return response


@router.put("/current/settings", response_model=OrganizationSettingsResponse)
def put_organization_settings(
    payload: OrganizationSettingsUpdateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:governance")),
    db: Session = Depends(get_db),
) -> OrganizationSettingsResponse:
    """Update organization governance, subscription quotas, and retention policy."""
    return update_organization_settings(
        db,
        ctx=ctx,
        payload=payload,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/current/invitations", response_model=list[OrganizationInvitationResponse])
def get_organization_invitations(
    ctx: TenantContext = Depends(require_permission("org:members:manage")),
    db: Session = Depends(get_db),
) -> list[OrganizationInvitationResponse]:
    """List pending, accepted, revoked, and expired invitations for the active organization."""
    return list_organization_invitations(db, organization_id=ctx.organization.id)


@router.post(
    "/current/invitations",
    response_model=OrganizationInvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def post_organization_invitation(
    payload: OrganizationInvitationCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:members:manage")),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> OrganizationInvitationResponse:
    """Create a token-hashed expiring invitation for the active organization."""
    return create_organization_invitation(
        db,
        ctx=ctx,
        payload=payload,
        app_settings=settings,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.delete("/current/invitations/{invitation_id}", response_model=OrganizationInvitationResponse)
def delete_organization_invitation(
    invitation_id: uuid.UUID,
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:members:manage")),
    db: Session = Depends(get_db),
) -> OrganizationInvitationResponse:
    """Revoke a pending organization invitation."""
    return revoke_organization_invitation(
        db,
        ctx=ctx,
        invitation_id=invitation_id,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.get("/current/export", response_model=OrganizationExportResponse)
def get_organization_export(
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:governance")),
    db: Session = Depends(get_db),
) -> OrganizationExportResponse:
    """Export organization governance metadata, members, companies, and audit proof."""
    return export_organization_data(
        db,
        ctx=ctx,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )


@router.post("/current/retention/cleanup", response_model=RetentionCleanupResponse)
def post_organization_retention_cleanup(
    request: Request,
    ctx: TenantContext = Depends(require_permission("org:governance")),
    db: Session = Depends(get_db),
) -> RetentionCleanupResponse:
    """Run tenant-scoped operational retention cleanup without altering immutable financial logs."""
    return run_retention_cleanup(
        db,
        ctx=ctx,
        request_id=getattr(request.state, "request_id", None),
        ip_address=request.client.host if request.client else None,
    )
