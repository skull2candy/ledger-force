"""Application settings with strict production secret, DB, TLS, and CORS validation."""

import os
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["development", "staging", "production", "test"] = "development"
    app_name: str = "LedgerForge ERP"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    database_url: str = Field(
        default="postgresql+psycopg://ledgerforge:ledgerforge_dev_change_me@localhost:5432/ledgerforge",
        validation_alias=AliasChoices("database_url", "postgres_url"),
    )
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_pool_timeout: int = Field(default=30, ge=5, le=120)

    redis_url: str = Field(
        default="redis://localhost:6379/0",
        validation_alias=AliasChoices("redis_url", "kv_url"),
    )
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    secret_key: str = Field(
        default="dev-only-insecure-secret-key-replace-in-production-32bytes",
        min_length=32,
    )
    session_cookie_name: str = "lf_session"
    csrf_cookie_name: str = "lf_csrf"
    session_ttl_seconds: int = 43200  # 12 hours
    session_cookie_secure: bool = False
    session_cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    allowed_origins: str = "http://localhost:3000"
    enable_hsts: bool = False
    log_level: str = "INFO"
    log_format: Literal["json", "text"] = "text"
    rate_limit_auth_per_minute: int = 20
    rate_limit_api_per_minute: int = 120

    @property
    def cors_origins(self) -> list[str]:
        """Return parsed list of allowed CORS origins, including active Vercel deployment hosts."""
        origins = [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]
        if os.getenv("VERCEL") == "1":
            for env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
                host = os.getenv(env_key, "").strip()
                if host:
                    origin = host if host.startswith(("http://", "https://")) else f"https://{host}"
                    if origin not in origins:
                        origins.append(origin)
        return origins

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, value: str) -> str:
        """Use the installed psycopg driver with hosted PostgreSQL URLs."""
        scheme, separator, address = value.partition("://")
        if scheme in ("postgres", "postgresql") and separator:
            return f"postgresql+psycopg://{address}"
        return value

    @model_validator(mode="after")
    def validate_production_security(self) -> "Settings":
        """Fail fast if insecure development defaults remain enabled in production."""
        if self.environment == "production":
            if "dev-only-insecure" in self.secret_key or len(self.secret_key) < 32:
                raise ValueError("SECRET_KEY must be replaced with a strong secret in production.")
            if not self.session_cookie_secure:
                raise ValueError("SESSION_COOKIE_SECURE must be true in production.")
            if "ledgerforge_dev_change_me" in self.database_url or self.database_url.startswith("sqlite"):
                raise ValueError("Production DATABASE_URL must use a managed PostgreSQL credential, never dev defaults or SQLite.")
            if "*" in self.cors_origins:
                raise ValueError("Wildcard CORS origin '*' is prohibited in production.")
        return self


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
