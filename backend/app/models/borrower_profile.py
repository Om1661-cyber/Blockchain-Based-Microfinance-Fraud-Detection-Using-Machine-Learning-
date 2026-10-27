"""Borrower Profile and KYC Database Model"""

import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    Enum,
)
from sqlalchemy.orm import relationship
from app.database.database import Base


class KYCStatus(str, enum.Enum):
    PENDING = "PENDING"
    VERIFIED = "VERIFIED"
    REJECTED = "REJECTED"


class BorrowerProfile(Base):
    __tablename__ = "borrower_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )

    # Sensitive personal information encrypted at rest
    full_name_encrypted = Column(Text, nullable=False)
    phone_encrypted = Column(Text, nullable=False)

    # Deterministic SHA-256/HMAC hashes for lookup & deduplication without decrypting
    phone_hash = Column(String(64), nullable=False, index=True)
    national_id_hmac = Column(String(64), unique=True, nullable=False, index=True)

    kyc_status = Column(
        Enum(KYCStatus, name="kyc_status_enum"),
        default=KYCStatus.PENDING,
        nullable=False,
        index=True,
    )
    kyc_verified_at = Column(DateTime(timezone=True), nullable=True)
    kyc_verified_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    rejection_reason = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    user = relationship("User", foreign_keys=[user_id], backref="borrower_profile")
    verifier = relationship("User", foreign_keys=[kyc_verified_by])
