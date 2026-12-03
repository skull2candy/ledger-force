"""Health, liveness, and readiness endpoints."""

from datetime import datetime, timezone
import time

from fastapi import APIRouter, Depends, Response, status
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.redis import get_redis_client

router = APIRouter(tags=["health"])
_STARTED_AT_MONOTONIC = time.monotonic()


@router.get("/health/metrics")
def health_metrics(settings: Settings = Depends(get_settings)) -> dict[str, object]:
    """Non-sensitive process uptime and service metadata telemetry."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "uptime_seconds": round(time.monotonic() - _STARTED_AT_MONOTONIC, 2),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/live")
def liveness(settings: Settings = Depends(get_settings)) -> dict[str, str]:
    """Lightweight process liveness probe."""
    return {
        "status": "alive",
        "service": settings.app_name,
        "version": settings.app_version,
    }


@router.get("/health")
@router.get("/health/ready")
def health_check(
    response: Response,
    db: Session = Depends(get_db),
    redis_client: Redis = Depends(get_redis_client),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    """Verify PostgreSQL and Redis connectivity with latency timings."""
    pg_status: dict[str, object]
    t0 = time.perf_counter()
    try:
        db.execute(text("SELECT 1"))
        pg_status = {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 2),
        }
    except SQLAlchemyError as exc:
        pg_status = {"status": "error", "detail": str(exc.__class__.__name__)}

    redis_status: dict[str, object]
    t1 = time.perf_counter()
    try:
        redis_client.ping()
        redis_status = {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - t1) * 1000, 2),
        }
    except RedisError as exc:
        redis_status = {"status": "error", "detail": str(exc.__class__.__name__)}

    healthy = pg_status["status"] == "ok" and redis_status["status"] == "ok"
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return {
        "status": "healthy" if healthy else "degraded",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dependencies": {
            "postgres": pg_status,
            "redis": redis_status,
        },
    }
