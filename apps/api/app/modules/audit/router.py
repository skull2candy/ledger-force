"""Read-only tenant-scoped audit trail API."""

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import verify_organization_audit_chain
from app.core.context import TenantContext, require_permission
from app.core.database import get_db
from app.modules.audit.models import AuditLog

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditLogResponse(BaseModel):
    """Serialized audit log record."""

    id: uuid.UUID
    organization_id: uuid.UUID
    company_id: uuid.UUID | None
    actor_user_id: uuid.UUID | None
    actor_email: str | None
    action: str
    entity_type: str
    entity_id: str | None
    request_id: str | None
    ip_address: str | None
    metadata: dict[str, Any]
    sequence_no: int
    prev_event_hash: str
    event_hash: str
    created_at: datetime


class AuditChainVerificationResponse(BaseModel):
    """Cryptographic integrity verification summary for an organization's audit log."""

    organization_id: uuid.UUID
    valid: bool
    total_events: int
    verified_events: int
    latest_sequence_no: int
    latest_event_hash: str | None
    first_broken_sequence_no: int | None
    failure_reason: str | None


@router.get("/verify-integrity", response_model=AuditChainVerificationResponse)
def verify_audit_chain_integrity(
    ctx: TenantContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> AuditChainVerificationResponse:
    """Verify sequence continuity and SHA-256 hash chain integrity for the active organization."""
    report = verify_organization_audit_chain(db, ctx.organization.id)
    return AuditChainVerificationResponse(**report)


@router.get("", response_model=list[AuditLogResponse])
def list_audit_logs(
    company_id: uuid.UUID | None = Query(default=None),
    actor_user_id: uuid.UUID | None = Query(default=None),
    entity_type: str | None = Query(default=None),
    entity_id: str | None = Query(default=None),
    action: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: TenantContext = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
) -> list[AuditLogResponse]:
    """Return audit events strictly isolated to the active organization."""
    stmt = select(AuditLog).where(AuditLog.organization_id == ctx.organization.id)
    if company_id is not None:
        stmt = stmt.where(AuditLog.company_id == company_id)
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if entity_type is not None:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if action is not None:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))

    rows = list(
        db.scalars(
            stmt.order_by(AuditLog.sequence_no.desc(), AuditLog.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )
    return [
        AuditLogResponse(
            id=row.id,
            organization_id=row.organization_id,
            company_id=row.company_id,
            actor_user_id=row.actor_user_id,
            actor_email=row.actor_email,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            request_id=row.request_id,
            ip_address=row.ip_address,
            metadata=row.event_metadata,
            sequence_no=row.sequence_no,
            prev_event_hash=row.prev_event_hash,
            event_hash=row.event_hash,
            created_at=row.created_at,
        )
        for row in rows
    ]
