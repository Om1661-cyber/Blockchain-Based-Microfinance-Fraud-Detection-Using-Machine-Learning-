"""
Blockchain Outbox and Synchronization Database Models
=====================================================
Implements the Transactional Outbox Pattern to guarantee consistency between
PostgreSQL state mutations and on-chain EVM transactions.
"""

from datetime import datetime, timezone
import enum
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, Enum
from sqlalchemy.orm import relationship
from app.database.database import Base


class OutboxStatus(str, enum.Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"


class BlockchainOutbox(Base):
    __tablename__ = "blockchain_outbox"

    id = Column(Integer, primary_key=True, index=True)
    loan_id = Column(Integer, ForeignKey("loan_applications.id", ondelete="CASCADE"), nullable=False, index=True)
    action = Column(String(50), nullable=False)  # RECORD_SCORED_LOAN, UPDATE_STATUS, RECORD_CONSENT
    payload = Column(Text, nullable=False)  # JSON-encoded payload
    status = Column(Enum(OutboxStatus, name="outbox_status_enum"), default=OutboxStatus.PENDING, nullable=False, index=True)
    tx_hash = Column(String(66), nullable=True, index=True)
    attempts = Column(Integer, default=0, nullable=False)
    last_error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)

    loan = relationship("LoanApplication", back_populates="outbox_entries")


class BlockchainSyncState(Base):
    __tablename__ = "blockchain_sync_state"

    key = Column(String(50), primary_key=True)
    last_block = Column(Integer, default=0, nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc), nullable=False)
