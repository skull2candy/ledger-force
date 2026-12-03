"""Encryption, blind-index hashing, and masking helpers for sensitive banking data."""

import base64
import hashlib
import hmac

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_DOMAIN_SALT = b"ledgerforge-banking-at-rest-v1"
_INDEX_SALT = b"ledgerforge-banking-blind-index-v1"


def _derive_fernet_key(secret_key: str) -> bytes:
    """Derive a 32-byte URL-safe base64 key suitable for Fernet (AES-128-CBC + HMAC-SHA256)."""
    dk = hashlib.pbkdf2_hmac("sha256", secret_key.encode("utf-8"), _DOMAIN_SALT, 100_000, dklen=32)
    return base64.urlsafe_b64encode(dk)


def encrypt_sensitive_field(plaintext: str, *, secret_key: str | None = None) -> str:
    """Encrypt sensitive banking fields (account numbers, IBAN/routing) before persistence."""
    key = secret_key or get_settings().secret_key
    token = Fernet(_derive_fernet_key(key)).encrypt(plaintext.strip().encode("utf-8"))
    return token.decode("ascii")


def decrypt_sensitive_field(ciphertext: str, *, secret_key: str | None = None) -> str:
    """Decrypt encrypted banking field for explicitly authorized callers."""
    key = secret_key or get_settings().secret_key
    try:
        plain = Fernet(_derive_fernet_key(key)).decrypt(ciphertext.encode("ascii"))
        return plain.decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt sensitive banking field with configured key.") from exc


def blind_index_hmac(value: str, *, secret_key: str | None = None) -> str:
    """Compute deterministic HMAC-SHA256 digest for duplicate account number detection."""
    key = (secret_key or get_settings().secret_key).encode("utf-8") + _INDEX_SALT
    normalized = "".join(ch for ch in value.strip().upper() if ch.isalnum())
    return hmac.new(key, normalized.encode("utf-8"), hashlib.sha256).hexdigest()


def mask_account_number(account_number: str) -> str:
    """Mask account number showing only last 4 characters."""
    clean = account_number.strip()
    if len(clean) <= 4:
        return "X" * len(clean)
    return ("X" * (len(clean) - 4)) + clean[-4:]
