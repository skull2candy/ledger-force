"""Pydantic schemas for organizations and memberships."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
import uuid

from pydantic import BaseModel, EmailStr, Field

from app.core.rbac import OrgRole


class OrganizationCreateRequest(BaseModel):
    """Create a new tenant organization."""

    name: str = Field(min_length=2, max_length=160)


class OrganizationResponse(BaseModel):
    """Organization summary with caller's role."""

    id: uuid.UUID
    name: str
    slug: str
    role: str
    created_at: datetime


class OrganizationMemberAddRequest(BaseModel):
    """Add an existing registered user to the active organization."""

    email: EmailStr
    role: OrgRole = OrgRole.ORG_MEMBER


class OrganizationMemberResponse(BaseModel):
    """Organization membership entry."""

    membership_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class OrganizationSettingsResponse(BaseModel):
    """Organization-level subscription quotas and security governance settings."""

    organization_id: uuid.UUID
    plan_tier: str
    subscription_status: str
    max_companies: int
    max_users: int
    active_companies_count: int
    active_users_count: int
    pending_invitations_count: int
    require_mfa_for_admins: bool
    require_maker_checker_vouchers: bool
    maker_checker_threshold: Decimal
    data_retention_days: int
    session_idle_timeout_minutes: int
    billing_email: str | None
    updated_at: datetime


class OrganizationSettingsUpdateRequest(BaseModel):
    """Update organization subscription limits or security policies."""

    plan_tier: Literal["starter", "growth", "enterprise"] | None = None
    subscription_status: Literal["trial", "active", "past_due", "suspended"] | None = None
    max_companies: int | None = Field(default=None, ge=1, le=500)
    max_users: int | None = Field(default=None, ge=1, le=5000)
    require_mfa_for_admins: bool | None = None
    require_maker_checker_vouchers: bool | None = None
    maker_checker_threshold: Decimal | None = Field(default=None, ge=Decimal("0"))
    data_retention_days: int | None = Field(default=None, ge=365, le=36500)
    session_idle_timeout_minutes: int | None = Field(default=None, ge=15, le=43200)
    billing_email: EmailStr | None = None


class OrganizationInvitationCreateRequest(BaseModel):
    """Invite a new or existing user into the active organization."""

    email: EmailStr
    role: OrgRole = OrgRole.ORG_MEMBER
    expires_in_hours: int = Field(default=72, ge=1, le=720)


class OrganizationInvitationResponse(BaseModel):
    """Organization onboarding invitation summary."""

    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    role: str
    status: str
    expires_at: datetime
    accepted_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime
    invitation_token: str | None = None


class OrganizationExportResponse(BaseModel):
    """Tenant-scoped governance data export bundle."""

    exported_at: datetime
    organization: dict[str, Any]
    settings: dict[str, Any]
    members: list[dict[str, Any]]
    companies: list[dict[str, Any]]
    audit_integrity: dict[str, Any]


class RetentionCleanupResponse(BaseModel):
    """Summary of organization retention hygiene execution."""

    executed_at: datetime
    retention_days: int
    expired_sessions_purged: int
    expired_invitations_marked: int
    accounting_and_audit_records_preserved: bool
