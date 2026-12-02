"""
Blockchain Outbox Background Worker
===================================
Asynchronously processes pending outbox events, submits on-chain transactions,
implements exponential backoff retries, and records confirmed transaction receipts.
"""

from datetime import datetime, timezone, timedelta
import json
import logging
import threading
import time
from typing import Optional
from sqlalchemy.orm import Session

from app.database.database import SessionLocal
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.loan import LoanApplication, LoanStatus
from app.services.blockchain_service import blockchain_service

logger = logging.getLogger(__name__)


class BlockchainWorker:
    def __init__(self, poll_interval_seconds: float = 2.0, max_attempts: int = 5):
        self.poll_interval = poll_interval_seconds
        self.max_attempts = max_attempts
        self._running = False
        self._thread: Optional[threading.Thread] = None

    def start(self):
        """Starts background worker daemon thread."""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="BlockchainOutboxWorker")
        self._thread.start()
        logger.info("BlockchainOutboxWorker started.")

    def stop(self):
        """Stops background worker thread."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)
        logger.info("BlockchainOutboxWorker stopped.")

    def _run_loop(self):
        while self._running:
            try:
                with SessionLocal() as db:
                    self.process_pending_outbox(db)
            except Exception as e:
                logger.error(f"Error in BlockchainOutboxWorker loop: {e}", exc_info=True)
            time.sleep(self.poll_interval)

    def process_pending_outbox(self, db: Session, limit: int = 10, loan_id: Optional[int] = None) -> int:
        """
        Processes pending and retryable failed outbox entries.
        Returns the number of processed entries.
        """
        now = datetime.now(timezone.utc)
        query = db.query(BlockchainOutbox).filter(
            BlockchainOutbox.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED]),
            BlockchainOutbox.attempts < self.max_attempts,
        )
        if loan_id is not None:
            query = query.filter(BlockchainOutbox.loan_id == loan_id)

        # Fetch candidate entries prioritizing PENDING first
        items = query.order_by(BlockchainOutbox.status.desc(), BlockchainOutbox.id.asc()).limit(100).all()

        processed_count = 0
        for entry in items:
            if processed_count >= limit:
                break
            # Exponential backoff check: delay = 2^attempts seconds
            if entry.status == OutboxStatus.FAILED and entry.attempts > 0:
                backoff_delay = timedelta(seconds=2 ** entry.attempts)
                entry_time = entry.updated_at if entry.updated_at.tzinfo else entry.updated_at.replace(tzinfo=timezone.utc)
                if now < entry_time + backoff_delay:
                    continue  # Still in backoff window

            self._process_single_entry(db, entry)
            processed_count += 1

        return processed_count

    def _process_single_entry(self, db: Session, entry: BlockchainOutbox) -> None:
        """Processes one outbox entry and updates its status."""
        try:
            # Guard: Never anchor rejected loans or rejection statuses onto the blockchain
            if entry.loan_id:
                loan = db.query(LoanApplication).filter(LoanApplication.id == entry.loan_id).first()
                if loan and loan.status == LoanStatus.REJECTED:
                    logger.info(f"Skipping outbox entry #{entry.id}: Loan #{entry.loan_id} is in REJECTED status.")
                    db.delete(entry)
                    db.commit()
                    return

            payload = json.loads(entry.payload)
            action = entry.action.upper()

            if action == "UPDATE_STATUS" and payload.get("status") == "REJECTED":
                logger.info(f"Skipping outbox entry #{entry.id}: Rejected status is not anchored on blockchain.")
                db.delete(entry)
                db.commit()
                return
            tx_res = None

            if action == "RECORD_SCORED_LOAN":
                tx_res = blockchain_service.record_scored_loan_on_chain(
                    loan_id=entry.loan_id,
                    application_hash=payload["application_hash"],
                    risk_level=payload["risk_level"],
                    model_hash=payload.get("model_hash", "0x" + "00" * 32),
                    identity_hmac=payload.get("identity_hmac", "0x" + "00" * 32),
                    borrower_signature=payload.get("borrower_signature"),
                )
            elif action == "UPDATE_STATUS":
                tx_res = blockchain_service.update_loan_status_on_chain(
                    loan_id=entry.loan_id,
                    status_name=payload["status"],
                    new_application_hash=payload["application_hash"],
                )
            elif action == "RECORD_CONSENT":
                tx_res = blockchain_service.record_borrower_consent_on_chain(
                    loan_id=entry.loan_id,
                    signature=payload["signature"],
                )
            else:
                raise ValueError(f"Unknown outbox action: {action}")

            # Mark Confirmed
            entry.status = OutboxStatus.CONFIRMED
            entry.tx_hash = tx_res["transaction_hash"]
            entry.last_error = None
            entry.updated_at = datetime.now(timezone.utc)

            # Record in blockchain_transactions
            blockchain_service.save_blockchain_transaction_record(
                db=db,
                loan_id=entry.loan_id,
                tx_metadata=tx_res,
                status="CONFIRMED",
            )
            db.commit()
            logger.info(f"Outbox entry #{entry.id} ({action}) confirmed in tx {entry.tx_hash}")

        except Exception as e:
            db.rollback()
            entry.attempts += 1
            entry.status = OutboxStatus.FAILED
            entry.last_error = str(e)
            entry.updated_at = datetime.now(timezone.utc)
            db.commit()
            logger.warning(f"Outbox entry #{entry.id} failed (attempt {entry.attempts}/{self.max_attempts}): {e}")


# Global worker instance
blockchain_worker = BlockchainWorker()
