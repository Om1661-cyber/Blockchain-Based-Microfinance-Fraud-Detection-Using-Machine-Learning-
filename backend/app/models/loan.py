"""Loan Application Database Model"""

import enum
from datetime import datetime, timezone
from sqlalchemy import (
    Column,
    Integer,
    Float,
    String,
    DateTime,
    ForeignKey,
    Enum,
    CheckConstraint,
)
from sqlalchemy.orm import relationship
from app.database.database import Base

class LoanStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED_FOR_PROCESSING = "APPROVED_FOR_PROCESSING"
    MANUAL_REVIEW = "MANUAL_REVIEW"
    FRAUD_REVIEW = "FRAUD_REVIEW"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    DISBURSED = "DISBURSED"
    REPAYING = "REPAYING"
    DEFAULTED = "DEFAULTED"
    CLOSED = "CLOSED"

class LoanApplication(Base):
    __tablename__ = "loan_applications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    
    # Financial & Demographic Features
    age = Column(Integer, nullable=False)
    loan_amount = Column(Float, nullable=False)
    loan_duration_months = Column(Integer, nullable=False)
    monthly_income = Column(Float, nullable=False)
    employment_type = Column(String(50), nullable=False)
    existing_loans = Column(Integer, default=0, nullable=False)
    previous_defaults = Column(Integer, default=0, nullable=False)
    credit_score = Column(Integer, nullable=False)
    recent_applications = Column(Integer, default=0, nullable=False)
    repayment_history = Column(String(50), nullable=False)
    
    purpose = Column(String(100), default="Business Expansion", nullable=False)
    group_id = Column(Integer, ForeignKey("groups.id", ondelete="SET NULL"), nullable=True, index=True)

    status = Column(Enum(LoanStatus, name="loan_status_enum"), default=LoanStatus.PENDING, nullable=False, index=True)
    hash_version = Column(Integer, default=2, nullable=False)
    borrower_consent_signature = Column(String(132), nullable=True)
    borrower_wallet_address = Column(String(42), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("loan_amount > 0", name="chk_loan_amount_positive"),
        CheckConstraint("monthly_income > 0", name="chk_monthly_income_positive"),
        CheckConstraint("loan_duration_months > 0", name="chk_loan_duration_positive"),
        CheckConstraint("existing_loans >= 0", name="chk_existing_loans_non_negative"),
        CheckConstraint("previous_defaults >= 0", name="chk_previous_defaults_non_negative"),
        CheckConstraint("recent_applications >= 0", name="chk_recent_applications_non_negative"),
        CheckConstraint("age >= 18 AND age <= 100", name="chk_age_range"),
        CheckConstraint("credit_score >= 300 AND credit_score <= 850", name="chk_credit_score_range"),
    )

    # Relationships
    user = relationship("User", back_populates="loan_applications")
    group = relationship("Group", back_populates="loans")
    fraud_prediction = relationship("FraudPrediction", back_populates="loan_application", uselist=False, cascade="all, delete-orphan")
    blockchain_transactions = relationship("BlockchainTransaction", back_populates="loan_application")
    outbox_entries = relationship("BlockchainOutbox", back_populates="loan", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="loan_application")

    @property
    def blockchain_transaction(self):
        """Returns the most recent blockchain transaction record if any exists."""
        if self.blockchain_transactions:
            return self.blockchain_transactions[-1]
        return None
