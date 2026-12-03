"""Cryptographic helpers for passwords, opaque session tokens, CSRF, and TOTP MFA."""

import hashlib
import hmac
import secrets

import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_password_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)


def hash_password(password: str) -> str:
    """Hash a plaintext password with Argon2id."""
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if password hash parameters should be upgraded on login."""
    return _password_hasher.check_needs_rehash(password_hash)


def generate_opaque_token(num_bytes: int = 32) -> str:
    """Generate a URL-safe cryptographically random token."""
    return secrets.token_urlsafe(num_bytes)


def hash_token(raw_token: str, *, pepper: str = "") -> str:
    """Return SHA-256 hex digest of a session or CSRF token."""
    payload = f"{pepper}:{raw_token}" if pepper else raw_token
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two strings using constant-time equality."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def generate_totp_secret() -> str:
    """Generate a Base32 TOTP secret for MFA enrollment."""
    return pyotp.random_base32()


def build_totp_uri(secret: str, *, email: str, issuer: str = "LedgerForge ERP") -> str:
    """Build an otpauth:// provisioning URI for authenticator apps."""
    return pyotp.totp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code with a 1-step clock drift window."""
    if not code or not code.isdigit():
        return False
    totp = pyotp.TOTP(secret)
    return totp.verify(code, valid_window=1)
