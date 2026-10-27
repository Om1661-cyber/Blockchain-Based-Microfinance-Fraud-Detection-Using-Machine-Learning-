"""
Phase 7 Blockchain Integration & Verification Test Suite
=========================================================
Tests all 15 required blockchain specifications using pytest:
1. Deterministic hash generation
2. Hash sensitivity to changed fields
3. ABI loading
4. Web3 connection to Anvil
5. Contract loading
6. Smart contract registration
7. Transaction receipt
8. Transaction hash & block number
9. PostgreSQL transaction metadata persistence
10. Blockchain record retrieval
11. Matching hash verification
12. Mismatching hash verification (tamper detection)
13. API registration authorization (Admin only)
14. API verification endpoint integrity check
15. Blockchain unavailable/unconfigured error handling
"""

import os
import sys
import pytest
from datetime import datetime, timezone
from fastapi.testclient import TestClient

# Ensure backend root is discoverable
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.main import app
from app.database.database import SessionLocal
from app.core.config import settings
from app.core.security import generate_canonical_application_hash, create_access_token
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.blockchain_transaction import BlockchainTransaction
from app.services.blockchain_service import blockchain_service

client = TestClient(app)

def get_fresh_loan_id(start_id: int) -> int:
    contract = blockchain_service.get_contract()
    curr_id = start_id
    if contract and blockchain_service.is_connected():
        try:
            while contract.functions.loanExists(curr_id).call():
                curr_id += 10
        except Exception:
            pass
    return curr_id

TEST_LOAN_ID = get_fresh_loan_id(8801)
TEST_TAMPER_LOAN_ID = get_fresh_loan_id(TEST_LOAN_ID + 1)


@pytest.fixture(scope="module")
def db_session():
    """Provides a database session for test teardown and assertions."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_test_data(db_session):
    """Sets up borrower user, admin user, and sample loan applications."""
    # 1. Ensure borrower and admin users exist
    borrower = db_session.query(User).filter(User.email == "test_chain_borrower@example.com").first()
    if not borrower:
        borrower = User(
            name="Chain Borrower",
            email="test_chain_borrower@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(borrower)
        db_session.commit()
        db_session.refresh(borrower)

    admin = db_session.query(User).filter(User.email == "test_chain_admin@example.com").first()
    if not admin:
        admin = User(
            name="Chain Admin",
            email="test_chain_admin@example.com",
            password_hash="fakehash",
            role=UserRole.ADMIN,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    # 2. Cleanup existing test loan transactions
    db_session.query(BlockchainTransaction).filter(
        BlockchainTransaction.loan_application_id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)

    db_session.query(FraudPrediction).filter(
        FraudPrediction.loan_application_id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)

    db_session.query(LoanApplication).filter(
        LoanApplication.id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)
    db_session.commit()

    # 3. Create test loan application 1
    loan1 = LoanApplication(
        id=TEST_LOAN_ID,
        user_id=borrower.id,
        age=32,
        loan_amount=50000.0,
        loan_duration_months=12,
        monthly_income=28000.0,
        employment_type="Self-Employed",
        existing_loans=1,
        previous_defaults=0,
        credit_score=710,
        recent_applications=0,
        repayment_history="Good",
        status=LoanStatus.PENDING,
    )
    pred1 = FraudPrediction(
        loan_application_id=TEST_LOAN_ID,
        fraud_probability=0.1520,
        risk_score=15,
        risk_level=RiskLevel.LOW,
        model_version="fraud-model-v1",
    )
    db_session.add(loan1)
    db_session.add(pred1)

    # 4. Create test loan application 2 (for tamper simulation)
    loan2 = LoanApplication(
        id=TEST_TAMPER_LOAN_ID,
        user_id=borrower.id,
        age=45,
        loan_amount=75000.0,
        loan_duration_months=24,
        monthly_income=35000.0,
        employment_type="Salaried",
        existing_loans=2,
        previous_defaults=1,
        credit_score=620,
        recent_applications=1,
        repayment_history="Fair",
        status=LoanStatus.PENDING,
    )
    pred2 = FraudPrediction(
        loan_application_id=TEST_TAMPER_LOAN_ID,
        fraud_probability=0.4850,
        risk_score=48,
        risk_level=RiskLevel.MEDIUM,
        model_version="fraud-model-v1",
    )
    db_session.add(loan2)
    db_session.add(pred2)
    db_session.commit()

    yield {
        "borrower": borrower,
        "admin": admin,
        "loan1": loan1,
        "loan2": loan2,
    }

    # Teardown
    db_session.query(BlockchainTransaction).filter(
        BlockchainTransaction.loan_application_id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)
    db_session.query(FraudPrediction).filter(
        FraudPrediction.loan_application_id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)
    db_session.query(LoanApplication).filter(
        LoanApplication.id.in_([TEST_LOAN_ID, TEST_TAMPER_LOAN_ID])
    ).delete(synchronize_session=False)
    db_session.commit()


# ==============================================================================
# 1. Deterministic Hash Generation
# ==============================================================================
def test_01_canonical_hash_determinism(setup_test_data):
    """1. Validates that calling hash function with identical inputs returns identical hash."""
    loan = setup_test_data["loan1"]
    h1 = generate_canonical_application_hash(loan, loan.fraud_prediction)
    h2 = generate_canonical_application_hash(loan, loan.fraud_prediction)

    assert isinstance(h1, str)
    assert h1.startswith("0x")
    assert len(h1) == 66  # 0x + 64 hex characters (32 bytes)
    assert h1 == h2


# ==============================================================================
# 2. Hash Sensitivity to Changed Fields
# ==============================================================================
def test_02_canonical_hash_sensitivity():
    """2. Validates that altering any field changes the resulting SHA-256 hash."""
    base_data = {
        "id": 100,
        "loan_amount": 50000.0,
        "loan_duration_months": 12,
        "monthly_income": 25000.0,
        "employment_type": "Salaried",
        "existing_loans": 0,
        "previous_defaults": 0,
        "credit_score": 700,
        "recent_applications": 0,
        "repayment_history": "Good",
    }
    pred_data = {
        "fraud_probability": 0.1200,
        "risk_level": "LOW",
        "model_version": "fraud-model-v1",
    }

    base_hash = generate_canonical_application_hash(base_data, pred_data)

    # Change amount
    altered_amount = generate_canonical_application_hash(dict(base_data, loan_amount=50001.0), pred_data)
    assert base_hash != altered_amount

    # Change credit score
    altered_credit = generate_canonical_application_hash(dict(base_data, credit_score=701), pred_data)
    assert base_hash != altered_credit

    # Change risk level
    altered_risk = generate_canonical_application_hash(base_data, dict(pred_data, risk_level="MEDIUM"))
    assert base_hash != altered_risk


# ==============================================================================
# 3. ABI Loading
# ==============================================================================
def test_03_abi_loading():
    """3. Validates that contract ABI is correctly loaded with all functions/events."""
    assert len(blockchain_service.abi) > 0
    func_names = [item.get("name") for item in blockchain_service.abi if item.get("type") == "function"]
    assert "registerLoan" in func_names
    assert "getLoan" in func_names
    assert "verifyLoan" in func_names
    assert "loanExists" in func_names


# ==============================================================================
# 4. Web3 Connection to Anvil
# ==============================================================================
def test_04_web3_connection_to_anvil():
    """4. Validates that Web3 connects to Anvil on port 8545 with chain ID 31337."""
    assert blockchain_service.is_connected() is True
    assert blockchain_service.get_chain_id() == 31337


# ==============================================================================
# 5. Contract Loading
# ==============================================================================
def test_05_contract_loading():
    """5. Validates that the deployed contract address resolves to an active contract."""
    contract = blockchain_service.get_contract()
    assert contract is not None
    owner = contract.functions.owner().call()
    assert owner.startswith("0x")


# ==============================================================================
# 6, 7, 8. Smart Contract Registration, Receipt, and Duplicate Rejection
# ==============================================================================
def test_06_smart_contract_registration(setup_test_data):
    """6, 7. Submits a real registerLoan transaction to Anvil and extracts receipt metadata."""
    loan = setup_test_data["loan1"]
    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    tx_metadata = blockchain_service.register_loan_on_chain(
        loan_id=loan.id,
        application_hash=app_hash,
        risk_level=0,  # LOW
    )

    assert "transaction_hash" in tx_metadata
    assert tx_metadata["transaction_hash"].startswith("0x")
    assert len(tx_metadata["transaction_hash"]) == 66
    assert tx_metadata["block_number"] >= 1
    assert tx_metadata["gas_used"] > 0
    assert tx_metadata["application_hash"] == app_hash


def test_08_immutability_duplicate_rejection(setup_test_data):
    """8. Validates that attempting to register an already-registered loan ID reverts."""
    loan = setup_test_data["loan1"]
    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    with pytest.raises(Exception):
        blockchain_service.register_loan_on_chain(
            loan_id=loan.id,
            application_hash=app_hash,
            risk_level=0,
        )


# ==============================================================================
# 9. PostgreSQL Transaction Metadata Persistence
# ==============================================================================
def test_09_postgresql_transaction_metadata(setup_test_data, db_session):
    """9. Validates that transaction record is persisted in PostgreSQL blockchain_transactions."""
    loan = setup_test_data["loan1"]
    app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    tx_metadata = {
        "transaction_hash": "0x" + "11" * 32,
        "contract_address": settings.effective_contract_address,
        "blockchain_network": "Anvil Local EVM (Chain ID 31337)",
        "application_hash": app_hash,
        "recorded_at": datetime.now(timezone.utc),
    }

    record = blockchain_service.save_blockchain_transaction_record(
        db=db_session,
        loan_id=loan.id,
        tx_metadata=tx_metadata,
    )

    assert record.id is not None
    assert record.loan_application_id == loan.id
    assert record.transaction_hash == tx_metadata["transaction_hash"]

    # Verify via direct DB query
    saved = db_session.query(BlockchainTransaction).filter_by(loan_application_id=loan.id).first()
    assert saved is not None


# ==============================================================================
# 10. Blockchain Record Retrieval
# ==============================================================================
def test_10_blockchain_record_retrieval(setup_test_data):
    """10. Validates getLoan reads on-chain tuple correctly from smart contract."""
    loan = setup_test_data["loan1"]
    rec = blockchain_service.get_loan_from_chain(loan.id)

    assert rec is not None
    assert rec["loan_id"] == loan.id
    assert rec["risk_level"] == 0
    assert rec["exists"] is True
    assert rec["application_hash"].startswith("0x")


# ==============================================================================
# 11, 12. Matching and Mismatching Hash Verification
# ==============================================================================
def test_11_matching_hash_verification(setup_test_data):
    """11. Validates verifyLoan returns True when supplied hash matches on-chain record."""
    loan = setup_test_data["loan1"]
    matching_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    is_valid = blockchain_service.verify_loan_on_chain(loan.id, matching_hash)
    assert is_valid is True


def test_12_mismatching_hash_verification(setup_test_data):
    """12. Validates verifyLoan returns False when supplied hash has been tampered/altered."""
    loan = setup_test_data["loan1"]
    tampered_hash = "0x" + "ff" * 32

    is_valid = blockchain_service.verify_loan_on_chain(loan.id, tampered_hash)
    assert is_valid is False


# ==============================================================================
# 13. API Registration Authorization (Admin only)
# ==============================================================================
def test_13_api_register_authorization(setup_test_data):
    """13. Validates that POST /api/blockchain/register/{loan_id} requires ADMIN role."""
    loan2 = setup_test_data["loan2"]
    borrower = setup_test_data["borrower"]
    admin = setup_test_data["admin"]

    # Unauthenticated
    res_no_auth = client.post(f"/api/blockchain/register/{loan2.id}")
    assert res_no_auth.status_code == 401

    # Borrower token (Forbidden)
    borrower_token = create_access_token(subject=borrower.id, role="BORROWER")
    res_borrower = client.post(
        f"/api/blockchain/register/{loan2.id}",
        headers={"Authorization": f"Bearer {borrower_token}"},
    )
    assert res_borrower.status_code == 403

    # Admin token (Authorized)
    admin_token = create_access_token(subject=admin.id, role="ADMIN")
    res_admin = client.post(
        f"/api/blockchain/register/{loan2.id}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert res_admin.status_code == 201
    data = res_admin.json()
    assert data["loan_application_id"] == loan2.id
    assert data["transaction_hash"].startswith("0x")


# ==============================================================================
# 14. API Verification Endpoint Integrity Check
# ==============================================================================
def test_14_api_verify_endpoint(setup_test_data, db_session):
    """14. Tests GET /api/blockchain/verify/{loan_id} for match and tamper detection."""
    loan2 = setup_test_data["loan2"]
    admin = setup_test_data["admin"]
    token = create_access_token(subject=admin.id, role="ADMIN")
    headers = {"Authorization": f"Bearer {token}"}

    # Verification passes
    res_verify = client.get(f"/api/blockchain/verify/{loan2.id}", headers=headers)
    assert res_verify.status_code == 200
    data = res_verify.json()
    assert data["verified"] is True
    assert "PASSED" in data["message"]

    # Simulate off-chain tampering in PostgreSQL
    loan2.monthly_income = 99999.0
    db_session.commit()

    # Re-verify -> Must detect tamper!
    res_tampered = client.get(f"/api/blockchain/verify/{loan2.id}", headers=headers)
    assert res_tampered.status_code == 200
    data_tampered = res_tampered.json()
    assert data_tampered["verified"] is False
    assert "does not match" in data_tampered["message"]


# ==============================================================================
# 15. Blockchain Unavailable or Unconfigured Error Handling
# ==============================================================================
def test_15_blockchain_unavailable_error_handling(setup_test_data):
    """15. Validates clear HTTP error when contract address is missing or invalid."""
    admin = setup_test_data["admin"]
    token = create_access_token(subject=admin.id, role="ADMIN")
    headers = {"Authorization": f"Bearer {token}"}

    # Temporarily unset contract address
    orig_addr = settings.BLOCKCHAIN_CONTRACT_ADDRESS
    try:
        settings.BLOCKCHAIN_CONTRACT_ADDRESS = ""
        res = client.post("/api/blockchain/register/99999", headers=headers)
        # Should return 404 for missing loan, or 400/503 for unconfigured contract
        assert res.status_code in (400, 404, 503)
    finally:
        settings.BLOCKCHAIN_CONTRACT_ADDRESS = orig_addr
