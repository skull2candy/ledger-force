"""Pytest fixtures for LedgerForge ERP API unit and integration tests."""

import os
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.database import Base, get_db
from app.core.redis import get_redis_client
from app.main import create_app


class FakeRedis:
    """Minimal in-memory Redis test double for health and rate-limiter checks."""

    def __init__(self, *, healthy: bool = True) -> None:
        self.healthy = healthy

    def ping(self) -> bool:
        if not self.healthy:
            from redis.exceptions import ConnectionError

            raise ConnectionError("Simulated Redis outage")
        return True


@pytest.fixture()
def test_settings() -> Settings:
    """Return isolated test settings."""
    return Settings(
        environment="test",
        database_url=os.environ.get("TEST_DATABASE_URL", "sqlite+pysqlite:///:memory:"),
        redis_url="redis://localhost:6379/15",
        secret_key="test-only-secret-key-with-more-than-32-characters",
        session_cookie_secure=False,
    )


@pytest.fixture()
def db_session(test_settings: Settings) -> Generator[Session, None, None]:
    """Yield a clean database session per test."""
    url = test_settings.database_url
    if url.startswith("sqlite"):
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
            future=True,
        )

        @event.listens_for(engine, "connect")
        def _enable_sqlite_fks(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    else:
        engine = create_engine(url, pool_pre_ping=True, future=True)

    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        if url.startswith("sqlite"):
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
                conn.exec_driver_sql("PRAGMA foreign_keys=OFF")
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def fake_redis() -> FakeRedis:
    """Provide healthy fake Redis instance."""
    return FakeRedis(healthy=True)


@pytest.fixture()
def client(
    test_settings: Settings,
    db_session: Session,
    fake_redis: FakeRedis,
) -> Generator[TestClient, None, None]:
    """Provide FastAPI TestClient wired to isolated DB and Redis dependencies."""
    app = create_app(test_settings)
    app.dependency_overrides[get_settings] = lambda: test_settings
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_redis_client] = lambda: fake_redis

    with TestClient(app) as test_client:
        yield test_client
