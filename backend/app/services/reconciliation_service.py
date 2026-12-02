"""
Blockchain State Reconciliation Service
=======================================
Reads on-chain `LoanStatusChanged` and `LoanRegistered` events from the blockchain
since the last processed block, detects discrepancies with PostgreSQL, and
repairs outbox states or flags mismatches.
"""

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.models.loan import LoanApplication, LoanStatus
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus, BlockchainSyncState
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.audit_log import AuditLog
from app.services.blockchain_service import blockchain_service, STATUS_MAP_FROM_CONTRACT

logger = logging.getLogger(__name__)

CONTRACT_STATUS_TO_DB = {
    "Submitted": LoanStatus.PENDING,
    "UnderReview": LoanStatus.MANUAL_REVIEW,
    "Approved": LoanStatus.APPROVED,
    "Rejected": LoanStatus.REJECTED,
    "Disbursed": LoanStatus.DISBURSED,
    "Repaying": LoanStatus.REPAYING,
    "Defaulted": LoanStatus.DEFAULTED,
    "Closed": LoanStatus.CLOSED,
}


class ReconciliationService:
    def __init__(self):
        self.state_key = "last_reconciled_block"

    def get_last_processed_block(self, db: Session) -> int:
        record = db.query(BlockchainSyncState).filter(BlockchainSyncState.key == self.state_key).first()
        if record:
            return record.last_block
        return 0

    def set_last_processed_block(self, db: Session, block_number: int) -> None:
        record = db.query(BlockchainSyncState).filter(BlockchainSyncState.key == self.state_key).first()
        if not record:
            record = BlockchainSyncState(key=self.state_key, last_block=block_number)
            db.add(record)
        else:
            record.last_block = block_number
            record.updated_at = datetime.now(timezone.utc)
        db.commit()

    def reconcile_events(self, db: Session, to_block: Optional[int] = None) -> Dict[str, Any]:
        """
        Executes a reconciliation pass comparing on-chain events with database state.
        """
        if not blockchain_service.is_connected():
            return {"status": "skipped", "reason": "Blockchain node offline"}

        contract = blockchain_service.get_contract()
        if not contract:
            return {"status": "skipped", "reason": "Contract unconfigured"}

        w3 = blockchain_service.w3
        current_block = to_block if to_block is not None else w3.eth.block_number
        last_block = self.get_last_processed_block(db)

        if current_block <= last_block:
            return {
                "status": "up_to_date",
                "last_processed_block": last_block,
                "current_block": current_block,
                "events_processed": 0,
                "discrepancies": [],
            }

        from_block = max(0, last_block + 1)
        discrepancies: List[Dict[str, Any]] = []
        events_processed = 0

        try:
            # Query LoanStatusChanged events
            status_events = contract.events.LoanStatusChanged.get_logs(
                from_block=from_block,
                to_block=current_block,
            )

            for ev in status_events:
                events_processed += 1
                loan_id = int(ev.args["loanId"])
                to_code = int(ev.args["to"])
                on_chain_status_name = STATUS_MAP_FROM_CONTRACT.get(to_code, "Unknown")
                tx_hash = "0x" + ev.transactionHash.hex() if not ev.transactionHash.hex().startswith("0x") else ev.transactionHash.hex()

                loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
                if not loan:
                    discrepancies.append({
                        "loan_id": loan_id,
                        "type": "MISSING_LOCAL_LOAN",
                        "on_chain_status": on_chain_status_name,
                        "tx_hash": tx_hash,
                    })
                    continue

                if loan.status == LoanStatus.REJECTED:
                    continue

                # Ensure outbox entry is marked CONFIRMED if present
                outbox_entry = (
                    db.query(BlockchainOutbox)
                    .filter(BlockchainOutbox.loan_id == loan_id)
                    .order_by(BlockchainOutbox.id.desc())
                    .first()
                )
                if outbox_entry and outbox_entry.status != OutboxStatus.CONFIRMED:
                    outbox_entry.status = OutboxStatus.CONFIRMED
                    outbox_entry.tx_hash = tx_hash
                    outbox_entry.last_error = None
                    outbox_entry.updated_at = datetime.now(timezone.utc)

                # Ensure blockchain_transactions table has this record
                tx_record = db.query(BlockchainTransaction).filter(BlockchainTransaction.transaction_hash == tx_hash).first()
                if not tx_record:
                    new_tx = BlockchainTransaction(
                        loan_application_id=loan_id,
                        transaction_hash=tx_hash,
                        contract_address=contract.address,
                        blockchain_network=f"{settings.BLOCKCHAIN_NETWORK_NAME} (Chain ID {w3.eth.chain_id})",
                        blockchain_loan_id=loan_id,
                        application_hash="0x" + ev.args["newHash"].hex(),
                        hash_version=2,
                        status="CONFIRMED",
                        recorded_at=datetime.now(timezone.utc),
                    )
                    db.add(new_tx)

                # Check status alignment
                expected_db_status = CONTRACT_STATUS_TO_DB.get(on_chain_status_name)
                if expected_db_status and loan.status != expected_db_status:
                    # In extreme discrepancy, flag audit log
                    audit = AuditLog(
                        user_id=loan.user_id,
                        loan_application_id=loan.id,
                        action="BLOCKCHAIN_RECONCILIATION_FLAG",
                        description=(
                            f"Reconciliation discrepancy for Loan #{loan_id}: On-chain status is {on_chain_status_name}, "
                            f"local DB status is {loan.status.value}. Tx: {tx_hash}"
                        ),
                    )
                    db.add(audit)
                    discrepancies.append({
                        "loan_id": loan_id,
                        "type": "STATUS_MISMATCH",
                        "on_chain_status": on_chain_status_name,
                        "db_status": loan.status.value,
                        "tx_hash": tx_hash,
                    })

            self.set_last_processed_block(db, current_block)
            db.commit()

        except Exception as e:
            db.rollback()
            logger.error(f"Reconciliation failed between blocks {from_block}-{current_block}: {e}", exc_info=True)
            return {
                "status": "error",
                "error": str(e),
                "from_block": from_block,
                "current_block": current_block,
            }

        return {
            "status": "success",
            "from_block": from_block,
            "to_block": current_block,
            "events_processed": events_processed,
            "discrepancies": discrepancies,
        }


reconciliation_service = ReconciliationService()
