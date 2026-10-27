"""Fraud Prediction Database Model"""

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
    Boolean,
    JSON,
    CheckConstraint,
)
from sqlalchemy.orm import relationship
from app.database.database import Base

class RiskLevel(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"

class FraudPrediction(Base):
    __tablename__ = "fraud_predictions"

    id = Column(Integer, primary_key=True, index=True)
    loan_application_id = Column(
        Integer,
        ForeignKey("loan_applications.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    fraud_probability = Column(Float, nullable=False)
    risk_score = Column(Float, nullable=False)  # 0 to 100
    risk_level = Column(Enum(RiskLevel, name="risk_level_enum"), nullable=False, index=True)
    model_version = Column(String(50), default="fraud-model-v1", nullable=False)
    rule_flags = Column(JSON, nullable=True, default=list)
    flagged_for_manual_review = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    __table_args__ = (
        CheckConstraint("fraud_probability >= 0.0 AND fraud_probability <= 1.0", name="chk_fraud_prob_range"),
        CheckConstraint("risk_score >= 0.0 AND risk_score <= 100.0", name="chk_risk_score_range"),
    )

    loan_application = relationship("LoanApplication", back_populates="fraud_prediction")
