"""Blockchain Transaction Audit Database Model"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from app.database.database import Base

class BlockchainTransaction(Base):
    __tablename__ = "blockchain_transactions"

    id = Column(Integer, primary_key=True, index=True)
    loan_application_id = Column(
        Integer,
        ForeignKey("loan_applications.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    transaction_hash = Column(String(66), nullable=True, index=True)
    contract_address = Column(String(42), nullable=True)
    blockchain_network = Column(String(50), default="Remix VM / Local EVM", nullable=True)
    blockchain_loan_id = Column(Integer, nullable=True)
    application_hash = Column(String(66), nullable=True)
    hash_version = Column(Integer, default=2, nullable=False)
    status = Column(String(30), nullable=True)
    recorded_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)

    loan_application = relationship("LoanApplication", back_populates="blockchain_transactions")
