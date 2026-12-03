"""Smoke tests for health and readiness endpoints."""

from fastapi.testclient import TestClient

from tests.conftest import FakeRedis


def test_liveness_returns_alive(client: TestClient) -> None:
    resp = client.get("/api/v1/health/live")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "alive"
    assert body["service"] == "LedgerForge ERP"


def test_health_reports_healthy_when_postgres_and_redis_ok(client: TestClient) -> None:
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["dependencies"]["postgres"]["status"] == "ok"
    assert body["dependencies"]["redis"]["status"] == "ok"


def test_health_reports_503_degraded_when_redis_unavailable(
    client: TestClient,
    fake_redis: FakeRedis,
) -> None:
    fake_redis.healthy = False
    resp = client.get("/api/v1/health")
    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "degraded"
    assert body["dependencies"]["redis"]["status"] == "error"
