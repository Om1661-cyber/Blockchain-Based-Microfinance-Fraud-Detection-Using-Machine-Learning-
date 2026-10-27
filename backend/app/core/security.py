"""
Security & Cryptographic Utilities
==================================
Secure password hashing and verification using bcrypt,
JWT encoding and decoding with PyJWT,
and keccak256 canonical hashing for smart contract audit records.
"""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Union
import bcrypt
import jwt
from app.core.config import settings



def get_password_hash(password: str) -> str:
    """
    Hashes plain text password using bcrypt with automated salt generation.
    Passwords are never stored in plaintext.
    """
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt(rounds=12)
    hashed = bcrypt.hashpw(password_bytes, salt)
    return hashed.decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Verifies plain text password against stored bcrypt hash using constant-time comparison.
    """
    try:
        return bcrypt.checkpw(
            plain_password.encode("utf-8"),
            hashed_password.encode("utf-8"),
        )
    except Exception:
        return False


def create_access_token(
    subject: Union[str, int],
    role: str,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Generates signed JWT containing minimal essential claims:
    - sub (subject = user ID)
    - role (user role: BORROWER / ADMIN)
    - iat (issued at timestamp)
    - exp (expiration timestamp)
    Passwords and sensitive financial info are strictly excluded.
    """
    now = datetime.now(timezone.utc)
    if expires_delta:
        expire = now + expires_delta
    else:
        expire = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: Dict[str, Any] = {
        "sub": str(subject),
        "role": str(role),
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
    }
    encoded_jwt = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> Dict[str, Any]:
    """
    Decodes and cryptographically validates JWT signature and expiration.
    Raises jwt.ExpiredSignatureError or jwt.InvalidTokenError on failure.
    """
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
    )


import hashlib
import hmac


def generate_canonical_application_hash(
    loan_data: Any,
    prediction_data: Optional[Any] = None,
    hash_version: int = 2,
    secret_key: Optional[str] = None,
) -> str:
    """
    Generates a deterministic 32-byte cryptographic digest of the canonical application state.

    Version 1: Plain SHA-256 over financial and prediction fields (legacy).
    Version 2 (Default): HMAC-SHA256 with server-side secret HASH_HMAC_KEY, incorporating
                         loan lifecycle status and cryptographic model_hash.

    Returns:
    '0x' + 64 hexadecimal characters representing a bytes32 value for smart contract anchoring.
    """
    def _get(obj: Any, key: str, fallback: Any = None) -> Any:
        if obj is None:
            return fallback
        if isinstance(obj, dict):
            return obj.get(key, fallback)
        return getattr(obj, key, fallback)

    # Extract loan features
    loan_id = _get(loan_data, "id") or _get(loan_data, "loan_id", 0)
    amount = float(_get(loan_data, "loan_amount", 0.0))
    duration = int(_get(loan_data, "loan_duration_months", 0))
    income = float(_get(loan_data, "monthly_income", 0.0))
    employment = str(_get(loan_data, "employment_type", "")).strip()
    existing_loans = int(_get(loan_data, "existing_loans", 0))
    defaults = int(_get(loan_data, "previous_defaults", 0))
    credit_score = int(_get(loan_data, "credit_score", 0))
    recent_apps = int(_get(loan_data, "recent_applications", 0))
    repayment = str(_get(loan_data, "repayment_history", "")).strip()

    # Extract prediction metadata if available
    pred = prediction_data or _get(loan_data, "fraud_prediction")
    prob_val = _get(pred, "fraud_probability", 0.0)
    prob = float(prob_val) if prob_val is not None else 0.0

    risk_level_val = _get(pred, "risk_level", "UNKNOWN")
    risk_level = str(risk_level_val.value if hasattr(risk_level_val, "value") else risk_level_val).strip()

    model_version = str(_get(pred, "model_version", "fraud-model-v2")).strip()

    if hash_version == 1:
        # Legacy v1 canonical string (plain SHA-256)
        canonical_str = (
            f"loan_id:{loan_id}|"
            f"amount:{amount:.2f}|"
            f"duration:{duration}|"
            f"income:{income:.2f}|"
            f"employment:{employment}|"
            f"existing_loans:{existing_loans}|"
            f"defaults:{defaults}|"
            f"credit_score:{credit_score}|"
            f"recent_apps:{recent_apps}|"
            f"repayment:{repayment}|"
            f"prob:{prob:.4f}|"
            f"risk:{risk_level}|"
            f"version:{model_version}"
        )
        hash_hex = hashlib.sha256(canonical_str.encode("utf-8")).hexdigest()
        return "0x" + hash_hex

    # Version 2 (Production): HMAC-SHA256 with status and model_hash
    status_val = _get(loan_data, "status", "PENDING")
    status_str = str(status_val.value if hasattr(status_val, "value") else status_val).strip().upper()
    model_hash = str(_get(pred, "model_hash", "") or "").strip()

    canonical_str_v2 = (
        f"loan_id:{loan_id}|"
        f"amount:{amount:.2f}|"
        f"duration:{duration}|"
        f"income:{income:.2f}|"
        f"employment:{employment}|"
        f"existing_loans:{existing_loans}|"
        f"defaults:{defaults}|"
        f"credit_score:{credit_score}|"
        f"recent_apps:{recent_apps}|"
        f"repayment:{repayment}|"
        f"prob:{prob:.4f}|"
        f"risk:{risk_level}|"
        f"version:{model_version}|"
        f"status:{status_str}|"
        f"model_hash:{model_hash}"
    )

    salt_key = (secret_key or settings.HASH_HMAC_KEY or "fallback-microfinance-hash-salt-32chars").encode("utf-8")
    hmac_digest = hmac.new(salt_key, canonical_str_v2.encode("utf-8"), hashlib.sha256).hexdigest()
    return "0x" + hmac_digest


def verify_canonical_application_hash(
    loan_data: Any,
    expected_hash: str,
    prediction_data: Optional[Any] = None,
    hash_version: Optional[int] = None,
) -> bool:
    """Verifies that an off-chain loan matches an expected hash anchor across versions."""
    expected_clean = expected_hash.lower().strip()
    if hash_version is not None:
        return generate_canonical_application_hash(loan_data, prediction_data, hash_version=hash_version).lower() == expected_clean

    # Try v2 first, then fallback to v1
    if generate_canonical_application_hash(loan_data, prediction_data, hash_version=2).lower() == expected_clean:
        return True
    return generate_canonical_application_hash(loan_data, prediction_data, hash_version=1).lower() == expected_clean


