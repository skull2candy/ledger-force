"""Authentication, session, and MFA endpoints."""

import uuid

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.core.context import AuthContext, get_auth_context
from app.core.database import get_db, utcnow
from app.core.exceptions import AppError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import hash_token
from app.modules.audit.models import AuditLog
from app.modules.auth.models import User, UserSession
from app.modules.auth.schemas import (
    AcceptInvitationRequest,
    LoginRequest,
    MfaSetupResponse,
    MfaVerifyRequest,
    RegisterRequest,
    UserActivityEventResponse,
    UserSessionResponse,
)
from app.modules.auth.service import (
    accept_organization_invitation,
    authenticate_user,
    begin_totp_setup,
    build_session_context_payload,
    register_user_and_organization,
    verify_and_enable_totp,
)
from app.modules.tenants.models import OrganizationMembership

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response,
    *,
    raw_session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=settings.session_ttl_seconds,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=csrf_token,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        max_age=settings.session_ttl_seconds,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.delete_cookie(key=settings.csrf_cookie_name, path="/")


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(auth_rate_limiter()),
) -> dict[str, object]:
    """Register a new user, provision their first organization, and start a session."""
    user, _org, session, raw_token = register_user_and_organization(
        db,
        email=payload.email,
        full_name=payload.full_name,
        password=payload.password,
        organization_name=payload.organization_name,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    _set_auth_cookies(
        response,
        raw_session_token=raw_token,
        csrf_token=session.csrf_token,
        settings=settings,
    )
    return build_session_context_payload(db, user=user, session=session)


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(auth_rate_limiter()),
) -> dict[str, object]:
    """Authenticate an account and establish a cookie-backed session."""
    user, session, raw_token = authenticate_user(
        db,
        email=payload.email,
        password=payload.password,
        totp_code=payload.totp_code,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    _set_auth_cookies(
        response,
        raw_session_token=raw_token,
        csrf_token=session.csrf_token,
        settings=settings,
    )
    return build_session_context_payload(db, user=user, session=session)


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, bool]:
    """Revoke the current server-side session and clear auth cookies."""
    auth.session.revoked_at = utcnow()
    if auth.session.active_organization_id is not None:
        record_audit_event(
            db,
            organization_id=auth.session.active_organization_id,
            company_id=auth.session.active_company_id,
            actor_user_id=auth.user.id,
            actor_email=auth.user.email,
            action="auth.session.revoked",
            entity_type="user_session",
            entity_id=str(auth.session.id),
            request_id=getattr(request.state, "request_id", None),
            ip_address=request.client.host if request.client else None,
        )
    db.commit()
    _clear_auth_cookies(response, settings)
    return {"logged_out": True}


@router.get("/me")
def me(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Return authenticated user profile, organizations, companies, FYs, and permissions."""
    return build_session_context_payload(db, user=auth.user, session=auth.session)


@router.get("/sessions", response_model=list[UserSessionResponse])
def list_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[UserSessionResponse]:
    """List active sessions belonging to the authenticated user."""
    now = utcnow()
    sessions = list(
        db.scalars(
            select(UserSession)
            .where(
                UserSession.user_id == auth.user.id,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > now,
            )
            .order_by(UserSession.last_seen_at.desc())
        ).all()
    )
    return [
        UserSessionResponse(
            id=item.id,
            user_agent=item.user_agent,
            ip_address=item.ip_address,
            created_at=item.created_at,
            last_seen_at=item.last_seen_at,
            expires_at=item.expires_at,
            is_current=item.id == auth.session.id,
        )
        for item in sessions
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: uuid.UUID,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Revoke one of the authenticated user's own sessions."""
    target = db.scalar(
        select(UserSession).where(
            UserSession.id == session_id,
            UserSession.user_id == auth.user.id,
        )
    )
    if target is None:
        raise AppError(
            code="SESSION_NOT_FOUND",
            message="Session not found.",
            status_code=status.HTTP_404_NOT_FOUND,
        )
    target.revoked_at = utcnow()
    db.commit()
    return {"revoked": True}


@router.post("/mfa/totp/setup", response_model=MfaSetupResponse)
def mfa_setup(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> MfaSetupResponse:
    """Begin TOTP MFA setup for the authenticated user."""
    secret, uri = begin_totp_setup(db, user=auth.user)
    return MfaSetupResponse(secret=secret, provisioning_uri=uri)


@router.post("/mfa/totp/verify")
def mfa_verify(
    payload: MfaVerifyRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> dict[str, bool]:
    """Verify TOTP code and enable MFA."""
    verify_and_enable_totp(db, user=auth.user, code=payload.code)
    return {"mfa_enabled": True}


@router.post("/accept-invitation", status_code=status.HTTP_201_CREATED)
def accept_invitation(
    payload: AcceptInvitationRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    _: None = Depends(auth_rate_limiter()),
) -> dict[str, object]:
    """Accept an expiring invitation token and establish a tenant-scoped session."""
    current_user: User | None = None
    raw_cookie = request.cookies.get(settings.session_cookie_name)
    if raw_cookie:
        digest = hash_token(raw_cookie, pepper=settings.secret_key)
        existing_session = db.scalar(select(UserSession).where(UserSession.token_hash == digest))
        now = utcnow()
        if (
            existing_session is not None
            and existing_session.revoked_at is None
            and (
                existing_session.expires_at.replace(tzinfo=existing_session.expires_at.tzinfo or now.tzinfo)
                > now
            )
        ):
            candidate = db.get(User, existing_session.user_id)
            if candidate is not None and candidate.is_active:
                current_user = candidate

    user, session, raw_token = accept_organization_invitation(
        db,
        token=payload.token,
        full_name=payload.full_name,
        password=payload.password,
        totp_code=payload.totp_code,
        current_user=current_user,
        settings=settings,
        user_agent=request.headers.get("user-agent"),
        ip_address=request.client.host if request.client else None,
        request_id=getattr(request.state, "request_id", None),
    )
    _set_auth_cookies(
        response,
        raw_session_token=raw_token,
        csrf_token=session.csrf_token,
        settings=settings,
    )
    return build_session_context_payload(db, user=user, session=session)


@router.get("/activity", response_model=list[UserActivityEventResponse])
def user_activity_history(
    limit: int = Query(default=50, ge=1, le=200),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[UserActivityEventResponse]:
    """Return authentication and security activity history for the current user."""
    org_ids = list(
        db.scalars(
            select(OrganizationMembership.organization_id).where(
                OrganizationMembership.user_id == auth.user.id,
                OrganizationMembership.is_active.is_(True),
            )
        ).all()
    )
    if not org_ids:
        return []

    rows = list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.actor_user_id == auth.user.id,
                AuditLog.organization_id.in_(org_ids),
            )
            .order_by(AuditLog.created_at.desc())
            .limit(limit)
        ).all()
    )
    return [
        UserActivityEventResponse(
            id=row.id,
            organization_id=row.organization_id,
            company_id=row.company_id,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            ip_address=row.ip_address,
            request_id=row.request_id,
            metadata=row.event_metadata,
            created_at=row.created_at,
        )
        for row in rows
    ]
