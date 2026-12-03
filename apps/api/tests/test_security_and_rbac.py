"""Unit tests for cryptography, MFA TOTP, RBAC, and production config guards."""

import pyotp
import pytest

from app.core.config import Settings
from app.core.rbac import CompanyRole, OrgRole, resolve_effective_permissions
from app.core.security import (
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
    generate_totp_secret,
)


def test_argon2_password_hashing_and_verification() -> None:
    hashed = hash_password("StrongLedgerPass!2026")
    assert hashed.startswith("$argon2id$")
    assert verify_password("StrongLedgerPass!2026", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_token_hashing_is_deterministic_with_pepper() -> None:
    t1 = hash_token("raw-session-token", pepper="secret-a")
    t2 = hash_token("raw-session-token", pepper="secret-a")
    t3 = hash_token("raw-session-token", pepper="secret-b")
    assert t1 == t2
    assert t1 != t3
    assert len(t1) == 64


def test_totp_verification_accepts_valid_code_and_rejects_invalid() -> None:
    secret = generate_totp_secret()
    valid_code = pyotp.TOTP(secret).now()
    assert verify_totp_code(secret, valid_code) is True
    assert verify_totp_code(secret, "000000") is False


def test_rbac_least_privilege_resolution() -> None:
    viewer_perms = resolve_effective_permissions(OrgRole.ORG_MEMBER, CompanyRole.VIEWER)
    assert "company:read" in viewer_perms
    assert "company:create" not in viewer_perms
    assert "fy:close" not in viewer_perms

    owner_perms = resolve_effective_permissions(OrgRole.ORG_OWNER, None)
    assert "company:create" in owner_perms
    assert "fy:close" in owner_perms


def test_production_settings_reject_insecure_defaults() -> None:
    with pytest.raises(ValueError, match="SECRET_KEY"):
        Settings(
            environment="production",
            secret_key="dev-only-insecure-secret-key-replace-in-production-32bytes",
            session_cookie_secure=True,
        )

    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE"):
        Settings(
            environment="production",
            secret_key="a-completely-random-production-secret-key-over-32-chars",
            session_cookie_secure=False,
        )
