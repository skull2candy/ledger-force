"""Foundation background tasks for health verification and maintenance."""

from datetime import datetime, timezone

from app.worker.celery_app import celery_app


@celery_app.task(name="ledgerforge.worker.ping")
def worker_ping() -> dict[str, str]:
    """Verify background worker execution connectivity."""
    return {
        "status": "ok",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
    }
