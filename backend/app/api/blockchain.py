"""
Blockchain Audit & Tamper-Evident Verification API
===================================================
Exposes endpoints to anchor loan application hashes onto Anvil EVM,
query on-chain audit records, and cryptographically verify database integrity.
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_role
from app.core.security import generate_canonical_application_hash
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.loan import LoanApplication
from app.models.user import User, UserRole
from app.schemas.blockchain import (
    BlockchainTransactionResponse,
    BlockchainVerificationResponse,
)
from app.services.blockchain_service import blockchain_service

router = APIRouter()


@router.get(
    "/status",
    summary="Get blockchain node connectivity and contract configuration status",
)
def get_blockchain_status():
    """
    Returns live connectivity status to the Anvil local EVM node
    and the deployed contract address configuration.
    """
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
    }


@router.post(
    "/register/{loan_id}",
    response_model=BlockchainTransactionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Anchor loan application hash onto blockchain (Admin only)",
)
def register_loan_on_blockchain(
    loan_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN)),
):
    """
    Constructs a deterministic canonical application hash for the specified loan,
    submits an immutable registerLoan transaction to the smart contract on Anvil,
    and records the transaction metadata in the PostgreSQL blockchain_transactions table.
    Restricted to authorized administrators.
    """
    # 1. Fetch loan from database
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    # 2. Check if already anchored on-chain
    existing_tx = (
        db.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .first()
    )
    if existing_tx:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Loan #{loan_id} is already anchored on-chain (tx: {existing_tx.transaction_hash})",
        )

    # 3. Generate deterministic canonical application hash
    application_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    # 4. Map risk level to uint8 (0=LOW, 1=MEDIUM, 2=HIGH)
    risk_level_int = 1  # Default MEDIUM if unknown
    if loan.fraud_prediction and loan.fraud_prediction.risk_level:
        level_str = str(loan.fraud_prediction.risk_level.value if hasattr(loan.fraud_prediction.risk_level, "value") else loan.fraud_prediction.risk_level).upper()
        if level_str == "LOW":
            risk_level_int = 0
        elif level_str == "MEDIUM":
            risk_level_int = 1
        elif level_str == "HIGH":
            risk_level_int = 2

    # 5. Submit real transaction to Anvil via Web3.py
    try:
        tx_metadata = blockchain_service.register_loan_on_chain(
            loan_id=loan.id,
            application_hash=application_hash,
            risk_level=risk_level_int,
        )
    except RuntimeError as r_err:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(r_err),
        )
    except ValueError as v_err:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(v_err),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Blockchain transaction failed: {str(exc)}",
        )

    # 6. Save metadata to PostgreSQL blockchain_transactions table
    record = blockchain_service.save_blockchain_transaction_record(
        db=db,
        loan_id=loan.id,
        tx_metadata=tx_metadata,
    )

    # 7. Audit log event
    audit_entry = AuditLog(
        user_id=current_admin.id,
        loan_application_id=loan.id,
        action="BLOCKCHAIN_RECORDED",
        description=(
            f"Loan #{loan.id} audit hash {application_hash[:10]}... anchored on Anvil "
            f"tx: {tx_metadata['transaction_hash'][:12]}... block #{tx_metadata['block_number']}"
        ),
    )
    db.add(audit_entry)
    db.commit()

    return record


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
    """
    Retrieves the blockchain transaction metadata for a loan application.
    Authorized for the loan owner (borrower) or an administrator.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    # Access control: borrower can only access their own loan
    if current_user.role != UserRole.ADMIN and loan.user_id != current_user.id:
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
    Recomputes the deterministic SHA-256 canonical hash of the current off-chain application state
    and compares it directly against the immutable hash anchored on the smart contract.
    Returns verified=True if the hashes match, or verified=False if a mismatch is detected.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found in database",
        )

    # Access control: borrower can only verify their own loan
    if current_user.role != UserRole.ADMIN and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to verify this loan record",
        )

    # 1. Recompute canonical hash from off-chain database state
    computed_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    # 2. Query smart contract for on-chain recorded hash
    on_chain_record = blockchain_service.get_loan_from_chain(loan_id)

    # 3. Retrieve PostgreSQL transaction metadata if exists
    tx_record = (
        db.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .order_by(BlockchainTransaction.id.desc())
        .first()
    )
    tx_hash = tx_record.transaction_hash if tx_record else ""

    if not on_chain_record or not on_chain_record.get("exists"):
        return BlockchainVerificationResponse(
            verified=False,
            loan_id=loan_id,
            computed_application_hash=computed_hash,
            blockchain_application_hash="",
            transaction_hash=tx_hash,
            message="No on-chain audit record exists for this loan application. It has not been anchored to the blockchain yet.",
        )

    blockchain_hash = on_chain_record["application_hash"]
    is_match = computed_hash.lower() == blockchain_hash.lower()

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
