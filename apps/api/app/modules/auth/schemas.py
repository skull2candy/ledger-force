"""Pydantic schemas for authentication, sessions, and MFA."""

from datetime import datetime
from typing import Any
import uuid

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    """Payload to register a user and bootstrap their initial organization."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=10, max_length=128)
    organization_name: str = Field(min_length=2, max_length=160)


class LoginRequest(BaseModel):
    """Payload to authenticate an existing user."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)


class UserResponse(BaseModel):
    """Public profile of the authenticated user."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    mfa_enabled: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserSessionResponse(BaseModel):
    """Active or recent session metadata."""

    id: uuid.UUID
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime
    is_current: bool


class MfaSetupResponse(BaseModel):
    """TOTP provisioning payload for authenticator apps."""

    secret: str
    provisioning_uri: str


class MfaVerifyRequest(BaseModel):
    """TOTP verification payload to activate MFA."""

    code: str = Field(min_length=6, max_length=8)


class AcceptInvitationRequest(BaseModel):
    """Accept an organization invitation and establish an authenticated session."""

    token: str = Field(min_length=16, max_length=256)
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    password: str | None = Field(default=None, min_length=10, max_length=128)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)


class UserActivityEventResponse(BaseModel):
    """Authenticated user's own security and audit activity event."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str | None
    ip_address: str | None
    request_id: str | None
    metadata: dict[str, Any]
    created_at: datetime
