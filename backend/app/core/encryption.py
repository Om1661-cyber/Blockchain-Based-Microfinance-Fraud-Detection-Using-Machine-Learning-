"""
Field-Level Encryption and Cryptographic HMAC Utilities
======================================================
Provides Fernet symmetric authenticated encryption for sensitive borrower profile
fields at rest (full name, phone number) and HMAC-SHA256 one-way deterministic hashing
for identity deduplication without storing raw national identifiers.
"""

import base64
import hashlib
import hmac
from typing import Optional
from cryptography.fernet import Fernet
from app.core.config import settings

# Default 32-byte key for local development and unit tests if not set in environment
DEV_FALLBACK_ENCRYPTION_KEY = b"zJ7nL4vW8xK2qM5yP9sB1tD3fG6hJ8kL0mN2pQ4rS6t="


def _get_fernet_key() -> bytes:
    key_str = (settings.PROFILE_ENCRYPTION_KEY or "").strip()
    if key_str:
        try:
            key_bytes = key_str.encode("utf-8")
            # Validate base64 length (Fernet keys are 32 url-safe base64 encoded bytes = 44 chars)
            base64.urlsafe_b64decode(key_bytes)
            return key_bytes
        except Exception:
            pass
    # If in dev or test mode, use fallback key
    if settings.ENVIRONMENT.lower() in ("development", "test"):
        return DEV_FALLBACK_ENCRYPTION_KEY

    raise ValueError("Valid PROFILE_ENCRYPTION_KEY must be provided in production mode.")


def get_fernet() -> Fernet:
    return Fernet(_get_fernet_key())


def encrypt_field(plain_text: str) -> str:
    """Encrypts sensitive plaintext string using Fernet AES-128-CBC + HMAC-SHA256."""
    if not plain_text:
        return ""
    f = get_fernet()
    encrypted = f.encrypt(plain_text.strip().encode("utf-8"))
    return encrypted.decode("utf-8")


def decrypt_field(cipher_text: str) -> str:
    """Decrypts Fernet ciphertext token back to plaintext string."""
    if not cipher_text:
        return ""
    f = get_fernet()
    decrypted = f.decrypt(cipher_text.strip().encode("utf-8"))
    return decrypted.decode("utf-8")


def compute_hmac(value: str, secret_key: Optional[str] = None) -> str:
    """
    Computes a deterministic HMAC-SHA256 hex digest for one-way identity lookup.
    Prevents storage of raw national ID numbers while allowing strict uniqueness enforcement.
    """
    if not value:
        return ""
    key = (secret_key or settings.IDENTITY_HMAC_KEY or "fallback-dev-identity-hmac-key").strip()
    normalized_val = value.strip().upper()
    return hmac.new(
        key.encode("utf-8"),
        normalized_val.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
