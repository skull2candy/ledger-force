"""Verify Marketplace connection strings and explicit environment overrides."""

import pytest

from app.core.config import Settings


@pytest.mark.parametrize(
    ("variable", "scheme"),
    [("DATABASE_URL", "postgresql"), ("POSTGRES_URL", "postgres")],
)
def test_hosted_postgres_url_uses_psycopg(
    monkeypatch: pytest.MonkeyPatch, variable: str, scheme: str
) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    address = "ledgerforge@db.example.com/books?sslmode=require"
    monkeypatch.setenv(variable, f"{scheme}://{address}")

    assert Settings(_env_file=None).database_url == f"postgresql+psycopg://{address}"


def test_hosted_redis_accepts_marketplace_url_and_explicit_override(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("KV_URL", "rediss://redis.example.com:6379/0")
    assert Settings(_env_file=None).redis_url == "rediss://redis.example.com:6379/0"

    monkeypatch.setenv("REDIS_URL", "rediss://override.example.com:6379/0")
    assert Settings(_env_file=None).redis_url == "rediss://override.example.com:6379/0"
