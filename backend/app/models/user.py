"""User Database Model"""

import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, Enum
from sqlalchemy.orm import relationship
from app.database.database import Base

class UserRole(str, enum.Enum):
    BORROWER = "BORROWER"
    ADMIN = "ADMIN"
    LOAN_OFFICER = "LOAN_OFFICER"
    AUDITOR = "AUDITOR"
    REGULATOR = "REGULATOR"

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(UserRole, name="user_role_enum"), default=UserRole.BORROWER, nullable=False)
    failed_login_attempts = Column(Integer, default=0, nullable=False)
    locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    # Wallet is linked only after a backend-verified signature challenge.
    wallet_address = Column(String(42), unique=True, nullable=True, index=True)
    wallet_challenge_message = Column(String(600), nullable=True)
    wallet_challenge_expires_at = Column(DateTime(timezone=True), nullable=True)

    loan_applications = relationship("LoanApplication", back_populates="user")
    audit_logs = relationship("AuditLog", back_populates="user")
    refresh_tokens = relationship("RefreshToken", back_populates="user", cascade="all, delete-orphan")
    consents = relationship("ConsentRecord", back_populates="user", cascade="all, delete-orphan")
