"""
Authentication & Authorization Service
======================================
Encapsulates user querying, password hashing, credential validation,
role assignment, and authentication-related audit trail recording.
"""

from typing import Optional, Tuple
from sqlalchemy.orm import Session
from app.models.user import User, UserRole
from app.models.audit_log import AuditLog
from app.core.security import get_password_hash, verify_password
from app.schemas.auth import UserRegisterRequest


def create_audit_record(
    db: Session,
    action: str,
    description: str,
    user_id: Optional[int] = None,
    loan_application_id: Optional[int] = None,
) -> AuditLog:
    """
    Safely writes an audit event to the audit_logs table.
    Passwords, password hashes, and JWT tokens are NEVER stored in audit logs.
    """
    audit = AuditLog(
        user_id=user_id,
        loan_application_id=loan_application_id,
        action=action,
        description=description,
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return audit


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """
    Queries user by normalized email address.
    """
    normalized_email = email.strip().lower()
    return db.query(User).filter(User.email == normalized_email).first()


def get_user_by_id(db: Session, user_id: int) -> Optional[User]:
    """
    Queries user by primary key ID.
    """
    return db.query(User).filter(User.id == user_id).first()


def create_user(
    db: Session,
    user_in: UserRegisterRequest,
    role: UserRole = UserRole.BORROWER,
) -> User:
    """
    Hashes password, saves user with designated role, and writes USER_REGISTERED audit log.
    Public registrations are constrained to UserRole.BORROWER.
    """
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

    # Record audit log (passwords/hashes strictly excluded)
    create_audit_record(
        db=db,
        action="USER_REGISTERED",
        description=f"New user registered with role {role.value} and email {normalized_email}",
        user_id=user.id,
    )

    return user


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> Tuple[Optional[User], str]:
    """
    Validates user credentials and logs audit records for both successful and failed attempts.
    Returns (user, message).
    """
    normalized_email = email.strip().lower()
    user = get_user_by_email(db, normalized_email)

    if not user:
        create_audit_record(
            db=db,
            action="LOGIN_FAILED",
            description=f"Failed login attempt for non-existent email: {normalized_email}",
            user_id=None,
        )
        return None, "Invalid credentials"

    if not verify_password(password, user.password_hash):
        create_audit_record(
            db=db,
            action="LOGIN_FAILED",
            description=f"Failed login attempt: invalid password for user ID {user.id}",
            user_id=user.id,
        )
        return None, "Invalid credentials"

    create_audit_record(
        db=db,
        action="LOGIN_SUCCESS",
        description=f"User ID {user.id} ({user.email}) successfully logged in with role {user.role.value}",
        user_id=user.id,
    )

    return user, "Authentication successful"
