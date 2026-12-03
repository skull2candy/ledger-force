"""Structured audit trail helper with per-organization SHA-256 hash chaining."""

import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.database import utcnow
from app.modules.audit.models import AuditLog

GENESIS_AUDIT_HASH = "0" * 64


def _iso_utc(dt: datetime) -> str:
    """Return a canonical UTC ISO-8601 string invariant across SQLite and PostgreSQL."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    else:
        dt = dt.astimezone(UTC)
    return dt.isoformat(timespec="microseconds")


def _normalize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Normalize metadata via JSON round-trip so hashed payloads match stored JSON."""
    if not metadata:
        return {}
    normalized: dict[str, Any] = json.loads(json.dumps(metadata, sort_keys=True, default=str))
    return normalized


def compute_audit_event_hash(
    *,
    event_id: uuid.UUID,
    organization_id: uuid.UUID,
    company_id: uuid.UUID | None,
    actor_user_id: uuid.UUID | None,
    actor_email: str | None,
    action: str,
    entity_type: str,
    entity_id: str | None,
    request_id: str | None,
    ip_address: str | None,
    metadata: dict[str, Any],
    sequence_no: int,
    prev_event_hash: str,
    created_at: datetime,
) -> str:
    """Compute a deterministic SHA-256 digest covering all immutable fields of an audit event."""
    payload = {
        "id": str(event_id),
        "organization_id": str(organization_id),
        "company_id": str(company_id) if company_id is not None else None,
        "actor_user_id": str(actor_user_id) if actor_user_id is not None else None,
        "actor_email": actor_email,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "request_id": request_id,
        "ip_address": ip_address,
        "metadata": _normalize_metadata(metadata),
        "sequence_no": sequence_no,
        "prev_event_hash": prev_event_hash,
        "created_at": _iso_utc(created_at),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _latest_org_audit_tip(db: Session, organization_id: uuid.UUID) -> tuple[int, str]:
    """Return (sequence_no, event_hash) of the latest audit entry in db or pending session."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT 1 FROM organizations WHERE id = :org_id FOR UPDATE"),
            {"org_id": organization_id},
        )

    with db.no_autoflush:
        persisted = db.scalar(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.sequence_no.desc())
            .limit(1)
        )

    best_seq = persisted.sequence_no if persisted is not None else 0
    best_hash = persisted.event_hash if persisted is not None else GENESIS_AUDIT_HASH

    for pending in db.new:
        if isinstance(pending, AuditLog) and pending.organization_id == organization_id:
            pending_seq = getattr(pending, "sequence_no", 0) or 0
            if pending_seq > best_seq and pending.event_hash:
                best_seq = pending_seq
                best_hash = pending.event_hash

    return best_seq, best_hash


def record_audit_event(
    db: Session,
    *,
    organization_id: uuid.UUID,
    company_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_email: str | None = None,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    request_id: str | None = None,
    ip_address: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AuditLog:
    """Append an immutable, hash-chained audit log entry within the current transaction."""
    prev_seq, prev_hash = _latest_org_audit_tip(db, organization_id)
    sequence_no = prev_seq + 1
    event_id = uuid.uuid4()
    created_at = utcnow()
    safe_metadata = _normalize_metadata(metadata)
    event_hash = compute_audit_event_hash(
        event_id=event_id,
        organization_id=organization_id,
        company_id=company_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        ip_address=ip_address,
        metadata=safe_metadata,
        sequence_no=sequence_no,
        prev_event_hash=prev_hash,
        created_at=created_at,
    )

    entry = AuditLog(
        id=event_id,
        organization_id=organization_id,
        company_id=company_id,
        actor_user_id=actor_user_id,
        actor_email=actor_email,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        request_id=request_id,
        ip_address=ip_address,
        event_metadata=safe_metadata,
        sequence_no=sequence_no,
        prev_event_hash=prev_hash,
        event_hash=event_hash,
        created_at=created_at,
    )
    db.add(entry)
    return entry


def verify_organization_audit_chain(
    db: Session,
    organization_id: uuid.UUID,
) -> dict[str, Any]:
    """Verify sequence continuity and SHA-256 hash chain integrity for an organization."""
    rows = list(
        db.scalars(
            select(AuditLog)
            .where(AuditLog.organization_id == organization_id)
            .order_by(AuditLog.sequence_no.asc(), AuditLog.created_at.asc())
        ).all()
    )

    expected_seq = 1
    expected_prev = GENESIS_AUDIT_HASH
    verified_events = 0
    latest_hash: str | None = None

    for row in rows:
        if row.sequence_no != expected_seq:
            return {
                "organization_id": organization_id,
                "valid": False,
                "total_events": len(rows),
                "verified_events": verified_events,
                "latest_sequence_no": row.sequence_no,
                "latest_event_hash": row.event_hash,
                "first_broken_sequence_no": expected_seq,
                "failure_reason": f"Sequence gap or out-of-order entry: expected {expected_seq}, got {row.sequence_no}",
            }
        if row.prev_event_hash != expected_prev:
            return {
                "organization_id": organization_id,
                "valid": False,
                "total_events": len(rows),
                "verified_events": verified_events,
                "latest_sequence_no": rows[-1].sequence_no,
                "latest_event_hash": rows[-1].event_hash,
                "first_broken_sequence_no": row.sequence_no,
                "failure_reason": "Previous event hash mismatch detected.",
            }
        recomputed = compute_audit_event_hash(
            event_id=row.id,
            organization_id=row.organization_id,
            company_id=row.company_id,
            actor_user_id=row.actor_user_id,
            actor_email=row.actor_email,
            action=row.action,
            entity_type=row.entity_type,
            entity_id=row.entity_id,
            request_id=row.request_id,
            ip_address=row.ip_address,
            metadata=row.event_metadata or {},
            sequence_no=row.sequence_no,
            prev_event_hash=row.prev_event_hash,
            created_at=row.created_at,
        )
        if row.event_hash != recomputed:
            return {
                "organization_id": organization_id,
                "valid": False,
                "total_events": len(rows),
                "verified_events": verified_events,
                "latest_sequence_no": rows[-1].sequence_no,
                "latest_event_hash": rows[-1].event_hash,
                "first_broken_sequence_no": row.sequence_no,
                "failure_reason": "Event payload digest mismatch detected (possible tampering).",
            }
        verified_events += 1
        expected_seq += 1
        expected_prev = row.event_hash
        latest_hash = row.event_hash

    return {
        "organization_id": organization_id,
        "valid": True,
        "total_events": len(rows),
        "verified_events": verified_events,
        "latest_sequence_no": rows[-1].sequence_no if rows else 0,
        "latest_event_hash": latest_hash,
        "first_broken_sequence_no": None,
        "failure_reason": None,
    }
