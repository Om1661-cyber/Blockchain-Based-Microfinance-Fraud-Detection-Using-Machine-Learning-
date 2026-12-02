"""
Blockchain Audit & Tamper-Evident Verification API
===================================================
Exposes endpoints to anchor loan application hashes onto EVM,
query on-chain audit records, retrieve append-only lifecycle history,
handle EIP-712 borrower consent signing, check cross-institution stats,
and execute event-driven reconciliation.
"""

from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from web3 import Web3
from eth_account import Account
from eth_account.messages import encode_typed_data

from app.core.config import settings
from app.core.dependencies import get_current_user, require_role
from app.core.security import generate_canonical_application_hash, verify_canonical_application_hash
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.models.loan import LoanApplication, LoanStatus
from app.models.user import User, UserRole
from app.schemas.blockchain import (
    BlockchainTransactionResponse,
    BlockchainVerificationResponse,
)
from app.services.blockchain_service import blockchain_service
from app.services.blockchain_worker import blockchain_worker
from app.services.reconciliation_service import reconciliation_service
from app.services.kyc_service import kyc_service

router = APIRouter()


class BorrowerConsentRequest(BaseModel):
    wallet_address: str
    signature: str


@router.get(
    "/status",
    summary="Get blockchain node connectivity and contract configuration status",
)
def get_blockchain_status():
    """Returns live connectivity status to the EVM node and deployed contract."""
    connected = blockchain_service.is_connected()
    chain_id = blockchain_service.get_chain_id() if connected else None
    contract_addr = blockchain_service.get_contract_address()
    is_contract_ready = bool(connected and contract_addr and blockchain_service.get_contract())

    return {
        "status": "online" if connected else "offline",
        "rpc_url": blockchain_service.rpc_url,
        "chain_id": chain_id,
        "contract_address": contract_addr or None,
        "contract_configured": is_contract_ready,
        "network": f"{settings.BLOCKCHAIN_NETWORK_NAME} (Chain ID {chain_id})" if connected else "Disconnected",
        "explorer_base_url": settings.effective_explorer_base_url,
    }


@router.post(
    "/anchor/{loan_id}",
    response_model=BlockchainTransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Anchor / retry loan application hash onto blockchain (Admin only)",
)
def anchor_loan_on_blockchain(
    loan_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN)),
):
    """
    Submits or retries anchoring for a loan onto the blockchain.
    Uses outbox and on-chain check to prevent duplicate anchoring.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    if loan.status == LoanStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot anchor loan #{loan_id} onto blockchain: rejected applications are excluded from the blockchain ledger.",
        )

    # 1. Multi-source check: already anchored?
    if blockchain_service.is_loan_anchored(db, loan_id):
        existing_tx = (
            db.query(BlockchainTransaction)
            .filter(BlockchainTransaction.loan_application_id == loan_id)
            .order_by(BlockchainTransaction.id.asc())
            .first()
        )
        if existing_tx:
            return existing_tx

    # 2. Process pending outbox entries first
    blockchain_worker.process_pending_outbox(db, limit=5)

    # Re-check transaction table after worker pass
    tx = (
        db.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .order_by(BlockchainTransaction.id.desc())
        .first()
    )
    if tx:
        return tx

    # 3. Direct anchoring if outbox did not exist
    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)
    risk_level_int = 1
    if loan.fraud_prediction and loan.fraud_prediction.risk_level:
        lvl_str = str(loan.fraud_prediction.risk_level.value if hasattr(loan.fraud_prediction.risk_level, "value") else loan.fraud_prediction.risk_level).upper()
        if lvl_str == "LOW":
            risk_level_int = 0
        elif lvl_str == "MEDIUM":
            risk_level_int = 1
        elif lvl_str == "HIGH":
            risk_level_int = 2

    profile = kyc_service.get_profile_by_user_id(db, loan.user_id)
    id_hmac = profile.national_id_hmac if profile else ("0x" + "00" * 32)

    try:
        tx_metadata = blockchain_service.record_scored_loan_on_chain(
            loan_id=loan.id,
            application_hash=app_hash,
            risk_level=risk_level_int,
            model_hash=getattr(loan.fraud_prediction, "model_hash", None) or ("0x" + "00" * 32),
            identity_hmac=id_hmac,
            borrower_signature=loan.borrower_consent_signature,
        )
    except Exception as exc:
        # Fallback to register_loan_on_chain for v1 compatibility if needed
        try:
            tx_metadata = blockchain_service.register_loan_on_chain(
                loan_id=loan.id,
                application_hash=app_hash,
                risk_level=risk_level_int,
            )
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Blockchain anchoring failed: {str(exc)}",
            )

    record = blockchain_service.save_blockchain_transaction_record(
        db=db,
        loan_id=loan.id,
        tx_metadata=tx_metadata,
        status="CONFIRMED",
    )

    audit_entry = AuditLog(
        user_id=current_admin.id,
        loan_application_id=loan.id,
        action="BLOCKCHAIN_ANCHORED",
        description=(
            f"Loan #{loan.id} audit hash {app_hash[:10]}... anchored onto {tx_metadata['blockchain_network']} "
            f"tx: {tx_metadata['transaction_hash'][:12]}... block #{tx_metadata['block_number']}"
        ),
    )
    db.add(audit_entry)
    db.commit()

    return record


@router.post(
    "/register/{loan_id}",
    response_model=BlockchainTransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Legacy register loan alias for v1 test suites",
)
def register_loan_alias(
    loan_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN)),
):
    return anchor_loan_on_blockchain(loan_id=loan_id, db=db, current_admin=current_admin)


@router.get(
    "/{loan_id}",
    response_model=BlockchainTransactionResponse,
    summary="Get blockchain transaction record for a loan",
)
def get_blockchain_record(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieves blockchain transaction metadata for a loan application."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    if loan.status == LoanStatus.REJECTED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No blockchain audit record exists for loan #{loan_id} because the application was rejected.",
        )

    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_roles and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to view this loan's blockchain record",
        )

    tx_record = (
        db.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .order_by(BlockchainTransaction.id.desc())
        .first()
    )

    if not tx_record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No blockchain audit record has been recorded for loan #{loan_id} yet",
        )

    return tx_record


@router.get(
    "/history/{loan_id}",
    summary="Get append-only blockchain state snapshot history",
)
def get_loan_blockchain_history(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Queries getLoanHistory(loanId) returning complete immutable temporal audit trail."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")

    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_roles and loan.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied.")

    snapshots = blockchain_service.get_loan_history_from_chain(loan_id)
    tx_records = db.query(BlockchainTransaction).filter(BlockchainTransaction.loan_application_id == loan_id).all()

    # Link explorer URL if available
    for s in snapshots:
        tx_match = next((t for t in tx_records if t.application_hash.lower() == s["application_hash"].lower()), None)
        if tx_match:
            s["transaction_hash"] = tx_match.transaction_hash
            s["explorer_url"] = settings.get_explorer_tx_url(tx_match.transaction_hash)

    return {
        "loan_id": loan_id,
        "current_db_status": loan.status.value,
        "total_snapshots": len(snapshots),
        "snapshots": snapshots,
    }


@router.get(
    "/consent-message/{loan_id}",
    summary="Get EIP-712 typed data message for borrower consent signing",
)
def get_consent_message(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Returns exact EIP-712 struct data for MetaMask eth_signTypedData_v4."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if loan.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Access denied.")

    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)
    typed_data = blockchain_service.get_borrower_consent_typed_data(loan_id=loan.id, application_hash=app_hash)

    return {
        "loan_id": loan_id,
        "application_hash": app_hash,
        "typed_data": typed_data,
    }


@router.post(
    "/consent/{loan_id}",
    summary="Submit borrower EIP-712 consent signature",
)
def submit_borrower_consent(
    loan_id: int,
    consent_in: BorrowerConsentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Verifies borrower's EIP-712 signature over BorrowerConsent(loanId, applicationHash),
    confirms match with linked wallet, stores signature, and anchors on-chain.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if loan.user_id != current_user.id and current_user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="Access denied.")

    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)
    typed_data = blockchain_service.get_borrower_consent_typed_data(loan_id=loan.id, application_hash=app_hash)

    try:
        signable = encode_typed_data(full_message=typed_data)
        recovered_addr = Account.recover_message(signable, signature=consent_in.signature)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid cryptographic signature: {e}")

    if recovered_addr.lower() != consent_in.wallet_address.lower():
        raise HTTPException(
            status_code=400,
            detail=f"Signature signer ({recovered_addr}) does not match supplied wallet ({consent_in.wallet_address})",
        )

    loan.borrower_consent_signature = consent_in.signature
    loan.borrower_wallet_address = Web3.to_checksum_address(consent_in.wallet_address)
    db.commit()

    # If loan is already on-chain, anchor consent immediately or via outbox
    if blockchain_service.is_connected() and blockchain_service.get_contract():
        try:
            if blockchain_service.is_loan_anchored(db, loan_id):
                blockchain_service.record_borrower_consent_on_chain(loan.id, consent_in.signature)
        except Exception:
            pass

    return {
        "status": "success",
        "loan_id": loan.id,
        "signer_address": recovered_addr,
        "message": "Borrower cryptographic consent verified and recorded successfully.",
    }


@router.get(
    "/borrower-check/{user_id}",
    summary="Check cross-institution borrower registry stats",
)
def check_borrower_registry(
    user_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Queries on-chain registry for active loans, defaults, and blacklist flag."""
    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_roles and current_user.id != user_id:
        raise HTTPException(status_code=403, detail="Access denied.")

    profile = kyc_service.get_profile_by_user_id(db, user_id)
    if not profile or not profile.national_id_hmac:
        return {"status": "no_kyc", "active_loans": 0, "total_loans": 0, "defaults": 0, "is_blacklisted": False}

    stats = blockchain_service.check_borrower(profile.national_id_hmac)
    return {
        "user_id": user_id,
        "identity_hmac": profile.national_id_hmac[:12] + "...",
        **stats,
    }


@router.post(
    "/reconcile",
    summary="Trigger blockchain event reconciliation pass (Admin / Auditor)",
)
def trigger_reconciliation(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Executes reconciliation pass comparing on-chain events with local database."""
    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "AUDITOR", "ADMIN")]
    if current_user.role not in allowed_roles:
        raise HTTPException(status_code=403, detail="Access denied. Admin or Auditor role required.")

    result = reconciliation_service.reconcile_events(db)
    return result


@router.get(
    "/verify/{loan_id}",
    response_model=BlockchainVerificationResponse,
    summary="Cryptographically verify off-chain loan integrity against blockchain anchor",
)
def verify_loan_integrity(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Recomputes the canonical hash of the current off-chain application state
    and compares it directly against the immutable hash anchored on the smart contract.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    if loan.status == LoanStatus.REJECTED:
        return BlockchainVerificationResponse(
            verified=False,
            loan_id=loan_id,
            computed_application_hash=generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2),
            blockchain_application_hash="",
            transaction_hash="",
            message=f"Loan #{loan_id} was rejected and is excluded from blockchain anchoring.",
        )

    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_roles and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to verify this loan record",
        )

    # 1. Compute current off-chain hash
    computed_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)

    # 2. Query smart contract for latest on-chain recorded hash
    latest_on_chain = blockchain_service.get_latest_from_chain(loan_id)
    if not latest_on_chain:
        # Fallback to get_loan_from_chain
        legacy_rec = blockchain_service.get_loan_from_chain(loan_id)
        if legacy_rec and legacy_rec.get("exists"):
            blockchain_hash = legacy_rec["application_hash"]
        else:
            blockchain_hash = ""
    else:
        blockchain_hash = latest_on_chain["application_hash"]

    # 3. Retrieve PostgreSQL transaction metadata if exists
    tx_record = (
        db.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .order_by(BlockchainTransaction.id.desc())
        .first()
    )
    tx_hash = tx_record.transaction_hash if tx_record else ""

    if not blockchain_hash:
        return BlockchainVerificationResponse(
            verified=False,
            loan_id=loan_id,
            computed_application_hash=computed_hash,
            blockchain_application_hash="",
            transaction_hash=tx_hash,
            message="No on-chain audit record exists for this loan application. It has not been anchored to the blockchain yet.",
        )

    # Verify matching across v2 or v1
    is_match = verify_canonical_application_hash(loan, blockchain_hash, loan.fraud_prediction)

    if is_match:
        msg = "Tamper-evident verification PASSED: Off-chain application data exactly matches the immutable cryptographic hash anchored on the blockchain."
    else:
        msg = "The current off-chain application data does not match the hash recorded on the blockchain."

    return BlockchainVerificationResponse(
        verified=is_match,
        loan_id=loan_id,
        computed_application_hash=computed_hash,
        blockchain_application_hash=blockchain_hash,
        transaction_hash=tx_hash,
        message=msg,
    )
