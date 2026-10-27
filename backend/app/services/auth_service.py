"""
Authentication & Authorization Service
======================================
Encapsulates user querying, password hashing, credential validation,
lockout controls, rotating refresh tokens, and authentication audit trail recording.
"""

from datetime import datetime, timezone, timedelta
import hashlib
import re
import secrets
from typing import Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User, UserRole
from app.models.audit_log import AuditLog
from app.models.security_compliance import RefreshToken
from app.core.security import get_password_hash, verify_password, create_access_token
from app.schemas.auth import UserRegisterRequest


def validate_password_strength(password: str) -> None:
    """Enforces enterprise password strength requirements."""
    if len(password) < 8:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 8 characters long.",
        )
    if not re.search(r"[A-Z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one uppercase letter.",
        )
    if not re.search(r"[a-z]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one lowercase letter.",
        )
    if not re.search(r"\d", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one numeric digit.",
        )
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must contain at least one special character.",
        )


def create_audit_record(
    db: Session,
    action: str,
    description: str,
    user_id: Optional[int] = None,
    loan_application_id: Optional[int] = None,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> AuditLog:
    """
    Safely writes an audit event to the audit_logs table.
    Passwords and sensitive cryptographic keys are strictly excluded.
    """
    audit = AuditLog(
        user_id=user_id,
        loan_application_id=loan_application_id,
        action=action,
        description=description,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return audit


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Queries user by normalized email address."""
    normalized_email = email.strip().lower()
    return db.query(User).filter(User.email == normalized_email).first()


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """Queries user by primary key ID."""
    return db.query(User).filter(User.id == user_id).first()


def create_user(
    db: Session,
    user_in: UserRegisterRequest,
    role: UserRole = UserRole.BORROWER,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> User:
    """Validates password strength, hashes password, saves user, and emits audit log."""
    validate_password_strength(user_in.password)

    normalized_email = user_in.email.strip().lower()
    hashed_pwd = get_password_hash(user_in.password)

    user = User(
        name=user_in.name.strip(),
        email=normalized_email,
        password_hash=hashed_pwd,
        role=role,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    create_audit_record(
        db=db,
        action="USER_REGISTERED",
        description=f"New user registered with role {role.value} and email {normalized_email}",
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )

    return user


def authenticate_user(
    db: Session,
    email: str,
    password: str,
    ip_address: Optional[str] = None,
    user_agent: Optional[str] = None,
) -> Tuple[Optional[User], str]:
    """
    Validates user credentials, manages lockout state on repeated failures,
    and records audit logs.
    """
    normalized_email = email.strip().lower()
    user = get_user_by_email(db, normalized_email)
    now = datetime.now(timezone.utc)

    if not user:
        create_audit_record(
            db=db,
            action="LOGIN_FAILED",
            description=f"Login failed: email {normalized_email} does not exist",
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return None, "Invalid credentials"

    # Check lockout
    if user.locked_until:
        locked_time = user.locked_until if user.locked_until.tzinfo else user.locked_until.replace(tzinfo=timezone.utc)
        if now < locked_time:
            diff_secs = int((locked_time - now).total_seconds())
            diff_mins = max(1, (diff_secs + 59) // 60)
            create_audit_record(
                db=db,
                action="LOGIN_REJECTED_LOCKED",
                description=f"Login rejected for locked account {normalized_email}. Locked for {diff_mins} more minutes.",
                user_id=user.id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
            return None, f"Account temporarily locked due to repeated failed login attempts. Try again in {diff_mins} minutes."
        else:
            # Lockout expired
            user.locked_until = None
            user.failed_login_attempts = 0

    if not verify_password(password, user.password_hash):
        user.failed_login_attempts += 1
        if user.failed_login_attempts >= 5:
            user.locked_until = now + timedelta(minutes=15)
            lock_msg = f"Account locked after 5 failed attempts."
        else:
            lock_msg = f"Failed attempt {user.failed_login_attempts}/5."

        db.commit()
        create_audit_record(
            db=db,
            action="LOGIN_FAILED",
            description=f"Login failed for {normalized_email}. {lock_msg}",
            user_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        return None, "Invalid credentials"

    # Success: reset lockout counters
    user.failed_login_attempts = 0
    user.locked_until = None
    db.commit()

    create_audit_record(
        db=db,
        action="LOGIN_SUCCESSFUL",
        description=f"User {normalized_email} authenticated successfully with role {user.role.value}",
        user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    return user, "Success"


# --- REFRESH TOKEN ROTATION & REVOCATION ---

def create_refresh_token(db: Session, user_id: int) -> str:
    """Generates and stores a cryptographically secure, rotating refresh token."""
    raw_token = secrets.token_urlsafe(48)
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    record = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        revoked=False,
    )
    db.add(record)
    db.commit()
    return raw_token


def rotate_refresh_token(db: Session, raw_token: str) -> Tuple[User, str, str]:
    """
    Validates refresh token, revokes it, and issues a new access token and rotating refresh token.
    Enforces replay protection: if a revoked token is reused, all tokens for the user could be invalidated.
    """
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    record = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    now = datetime.now(timezone.utc)

    if not record:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")

    if record.revoked:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token has been revoked. Replay attack detected.",
        )

    exp = record.expires_at if record.expires_at.tzinfo else record.expires_at.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token has expired.")

    # Revoke current token
    record.revoked = True
    new_raw = secrets.token_urlsafe(48)
    new_hash = hashlib.sha256(new_raw.encode("utf-8")).hexdigest()
    record.replaced_by = new_hash

    # Issue new token
    new_record = RefreshToken(
        user_id=record.user_id,
        token_hash=new_hash,
        expires_at=now + timedelta(days=7),
        revoked=False,
    )
    db.add(new_record)
    db.commit()

    user = db.query(User).filter(User.id == record.user_id).first()
    new_access_token = create_access_token(subject=user.id, role=user.role.value)
    return user, new_access_token, new_raw


def revoke_refresh_token(db: Session, raw_token: str) -> bool:
    """Explicitly revokes a refresh token (e.g. on logout)."""
    token_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    record = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if record:
        record.revoked = True
        db.commit()
        return True
    return False
