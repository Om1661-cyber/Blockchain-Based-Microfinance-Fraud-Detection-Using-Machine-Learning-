"""
Phase 5 Test Suite: Production Blockchain Integration, Outbox Pattern, EIP-712 Oracle, and Reconciliation
========================================================================================================
Validates:
1. Salted HMAC-SHA256 canonical hashing with hash_version support.
2. EIP-712 oracle score generation and on-chain verification.
3. Append-only lifecycle state snapshots on-chain.
4. Borrower consent EIP-712 signing and server-side verification.
5. Transactional outbox worker with exponential backoff.
6. Event-driven blockchain reconciliation worker.
7. Cross-institution borrower registry check hook.
8. KeyProvider abstraction and key masking.
"""

import json
from datetime import datetime, timezone
import pytest
from eth_account import Account
from eth_account.messages import encode_typed_data
from fastapi.testclient import TestClient

from app.main import app
from app.database.database import get_db, SessionLocal
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.models.blockchain_transaction import BlockchainTransaction
from app.core.security import (
    create_access_token,
    get_password_hash,
    generate_canonical_application_hash,
    verify_canonical_application_hash,
)
from app.core.key_provider import get_key_provider, EnvKeyProvider, AWSKMSKeyProvider, VaultKeyProvider
from app.services.blockchain_service import blockchain_service
from app.services.blockchain_worker import blockchain_worker
from app.services.reconciliation_service import reconciliation_service
from app.services.kyc_service import kyc_service
from app.services.loan_service import create_loan_application, apply_admin_decision
from app.schemas.loan import LoanApplicationCreate

client = TestClient(app)


@pytest.fixture(scope="module")
def setup_phase5_data():
    db = SessionLocal()
    try:
        # Create Admin
        admin = db.query(User).filter(User.email == "admin_phase5@microfinance.org").first()
        if not admin:
            admin = User(
                email="admin_phase5@microfinance.org",
                password_hash=get_password_hash("AdminPass123!"),
                name="Phase 5 Admin",
                role=UserRole.ADMIN,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)

        # Create Borrower User
        borrower = db.query(User).filter(User.email == "borrower_phase5@microfinance.org").first()
        if not borrower:
            borrower = User(
                email="borrower_phase5@microfinance.org",
                password_hash=get_password_hash("BorrowerPass123!"),
                name="Phase 5 Borrower",
                role=UserRole.BORROWER,
            )
            db.add(borrower)
            db.commit()
            db.refresh(borrower)

        # Create Verified KYC Profile
        profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == borrower.id).first()
        if not profile:
            profile = kyc_service.submit_or_update_kyc(
                db=db,
                user_id=borrower.id,
                full_name="Phase5 Borrower",
                phone="9876543210",
                national_id="PHASE5-AADHAAR-1234",
            )
            profile = kyc_service.verify_kyc(db=db, profile_id=profile.id, admin_id=admin.id)

        admin_token = create_access_token(subject=admin.id, role=admin.role.value)
        borrower_token = create_access_token(subject=borrower.id, role=borrower.role.value)

        return {
            "admin": admin,
            "borrower": borrower,
            "profile": profile,
            "admin_token": admin_token,
            "borrower_token": borrower_token,
        }
    finally:
        db.close()


# ==============================================================================
# 1. Salted HMAC Hashing and Versioning
# ==============================================================================

def test_salted_hmac_hashing_versions():
    loan_dict = {
        "id": 101,
        "loan_amount": 50000.0,
        "loan_duration_months": 12,
        "monthly_income": 35000.0,
        "employment_type": "Salaried",
        "existing_loans": 0,
        "previous_defaults": 0,
        "credit_score": 750,
        "recent_applications": 0,
        "repayment_history": "Good",
        "status": "PENDING",
    }
    pred_dict = {
        "fraud_probability": 0.05,
        "risk_level": "LOW",
        "model_version": "fraud-model-v2",
        "model_hash": "0x" + "aa" * 32,
    }

    v1_hash = generate_canonical_application_hash(loan_dict, pred_dict, hash_version=1)
    v2_hash = generate_canonical_application_hash(loan_dict, pred_dict, hash_version=2)

    assert v1_hash.startswith("0x") and len(v1_hash) == 66
    assert v2_hash.startswith("0x") and len(v2_hash) == 66
    # v1 (plain SHA-256) and v2 (salted HMAC) must be completely distinct
    assert v1_hash != v2_hash

    # Status alteration alters v2 hash
    altered_status = dict(loan_dict, status="APPROVED")
    v2_altered_status = generate_canonical_application_hash(altered_status, pred_dict, hash_version=2)
    assert v2_hash != v2_altered_status

    # Model hash alteration alters v2 hash
    altered_model = dict(pred_dict, model_hash="0x" + "bb" * 32)
    v2_altered_model = generate_canonical_application_hash(loan_dict, altered_model, hash_version=2)
    assert v2_hash != v2_altered_model

    # Both hashes verify via verify_canonical_application_hash
    assert verify_canonical_application_hash(loan_dict, v2_hash, pred_dict) is True
    assert verify_canonical_application_hash(loan_dict, v1_hash, pred_dict) is True


# ==============================================================================
# 2. KeyProvider Abstraction & Masking
# ==============================================================================

def test_key_provider_abstraction():
    provider = get_key_provider("env")
    assert isinstance(provider, EnvKeyProvider)

    rec_addr = provider.get_recorder_address()
    score_addr = provider.get_scoring_address()
    assert rec_addr.startswith("0x") and len(rec_addr) == 42
    assert score_addr.startswith("0x") and len(score_addr) == 42

    # Verify repr masks private keys
    rep = repr(provider)
    assert "0x" in rep
    assert "keys masked" in rep
    assert provider.get_recorder_key() not in rep

    # Verify stubs
    kms = get_key_provider("aws_kms")
    assert isinstance(kms, AWSKMSKeyProvider)
    with pytest.raises(NotImplementedError):
        kms.get_recorder_key()

    vault = get_key_provider("vault")
    assert isinstance(vault, VaultKeyProvider)
    with pytest.raises(NotImplementedError):
        vault.get_recorder_key()


# ==============================================================================
# 3. EIP-712 Oracle Scoring & Anvil Anchoring
# ==============================================================================

def test_eip712_oracle_scoring_and_on_chain_record(setup_phase5_data):
    if not blockchain_service.is_connected() or not blockchain_service.get_contract():
        pytest.skip("EVM node or contract not available.")

    import time, random
    loan_id = int(time.time() * 1000) % 9000000 + random.randint(100, 9999)
    app_hash = "0x" + "12" * 32
    mod_hash = "0x" + "34" * 32
    id_hmac = "0x" + "56" * 32

    # Submit scored loan via EIP-712
    tx_meta = blockchain_service.record_scored_loan_on_chain(
        loan_id=loan_id,
        application_hash=app_hash,
        risk_level=0,  # LOW
        model_hash=mod_hash,
        identity_hmac=id_hmac,
    )

    assert tx_meta["transaction_hash"].startswith("0x")
    assert tx_meta["block_number"] > 0
    assert tx_meta["gas_used"] > 0

    # Verify loan can be queried
    chain_loan = blockchain_service.get_latest_from_chain(loan_id)
    assert chain_loan is not None
    assert chain_loan["status"] == "Submitted"
    assert chain_loan["application_hash"].lower() == app_hash.lower()


# ==============================================================================
# 4. Append-Only State Snapshots on Contract
# ==============================================================================

def test_append_only_history_snapshots():
    if not blockchain_service.is_connected() or not blockchain_service.get_contract():
        pytest.skip("EVM node or contract not available.")

    import time, random
    loan_id = int(time.time() * 1000) % 9000000 + random.randint(10000, 99999)
    app_hash_1 = "0x" + "a1" * 32
    app_hash_2 = "0x" + "a2" * 32

    # Step 1: Record initial submission
    blockchain_service.record_scored_loan_on_chain(
        loan_id=loan_id,
        application_hash=app_hash_1,
        risk_level=1,
        model_hash="0x" + "00" * 32,
        identity_hmac="0x" + "99" * 32,
    )

    # Step 2: Transition to UnderReview
    tx_res = blockchain_service.update_loan_status_on_chain(
        loan_id=loan_id,
        status_name="UnderReview",
        new_application_hash=app_hash_2,
    )
    assert tx_res["transaction_hash"].startswith("0x")

    # Step 3: Fetch history
    history = blockchain_service.get_loan_history_from_chain(loan_id)
    assert len(history) == 2
    assert history[0]["status"] == "Submitted"
    assert history[0]["application_hash"].lower() == app_hash_1.lower()
    assert history[1]["status"] == "UnderReview"
    assert history[1]["application_hash"].lower() == app_hash_2.lower()


# ==============================================================================
# 5. Outbox Worker & Retries
# ==============================================================================

def test_outbox_worker_lifecycle(setup_phase5_data):
    db = SessionLocal()
    try:
        borrower = setup_phase5_data["borrower"]

        # Create dummy loan in DB
        loan = LoanApplication(
            user_id=borrower.id,
            age=30,
            loan_amount=25000.0,
            loan_duration_months=6,
            purpose="Tool Purchase",
            monthly_income=20000.0,
            employment_type="Self-Employed",
            credit_score=700,
            repayment_history="Good",
            status=LoanStatus.PENDING,
        )
        db.add(loan)
        db.commit()
        db.refresh(loan)

        # Create PENDING outbox entry
        outbox_entry = BlockchainOutbox(
            loan_id=loan.id,
            action="RECORD_SCORED_LOAN",
            payload=json.dumps({
                "application_hash": "0x" + "88" * 32,
                "risk_level": 0,
                "model_hash": "0x" + "00" * 32,
                "identity_hmac": "0x" + "77" * 32,
            }),
            status=OutboxStatus.PENDING,
        )
        db.add(outbox_entry)
        db.commit()
        db.refresh(outbox_entry)

        # Run worker processing
        processed = blockchain_worker.process_pending_outbox(db, limit=5, loan_id=loan.id)
        assert processed >= 1

        db.refresh(outbox_entry)
        assert outbox_entry.status == OutboxStatus.CONFIRMED
        assert outbox_entry.tx_hash.startswith("0x")

        # Verify transaction table row was generated
        tx = db.query(BlockchainTransaction).filter(BlockchainTransaction.loan_application_id == loan.id).first()
        assert tx is not None
        assert tx.transaction_hash == outbox_entry.tx_hash

    finally:
        db.close()


# ==============================================================================
# 6. Borrower Consent EIP-712 Signing Endpoint
# ==============================================================================

def test_borrower_consent_endpoint(setup_phase5_data):
    borrower = setup_phase5_data["borrower"]
    token = setup_phase5_data["borrower_token"]

    db = SessionLocal()
    try:
        loan = LoanApplication(
            user_id=borrower.id,
            age=28,
            loan_amount=15000.0,
            loan_duration_months=6,
            purpose="Artisan Supplies",
            monthly_income=18000.0,
            employment_type="Self-Employed",
            credit_score=710,
            repayment_history="Good",
            status=LoanStatus.PENDING,
        )
        db.add(loan)
        db.commit()
        db.refresh(loan)
        loan_id = loan.id
    finally:
        db.close()

    # 1. Fetch consent message
    msg_resp = client.get(
        f"/api/blockchain/consent-message/{loan_id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert msg_resp.status_code == 200
    msg_data = msg_resp.json()
    typed_data = msg_data["typed_data"]

    # 2. Sign with a mock borrower wallet
    mock_wallet = Account.create()
    signable = encode_typed_data(full_message=typed_data)
    signed = Account.sign_message(signable, private_key=mock_wallet.key)

    # 3. Submit consent signature
    sub_resp = client.post(
        f"/api/blockchain/consent/{loan_id}",
        json={
            "wallet_address": mock_wallet.address,
            "signature": signed.signature.hex(),
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert sub_resp.status_code == 200
    assert sub_resp.json()["status"] == "success"

    # Verify DB stored consent
    db = SessionLocal()
    try:
        updated_loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
        assert updated_loan.borrower_wallet_address.lower() == mock_wallet.address.lower()
        assert updated_loan.borrower_consent_signature == signed.signature.hex()
    finally:
        db.close()


# ==============================================================================
# 7. Reconciliation Service
# ==============================================================================

def test_reconciliation_service():
    db = SessionLocal()
    try:
        res = reconciliation_service.reconcile_events(db)
        assert res["status"] in ("success", "up_to_date")
        assert "events_processed" in res or "discrepancies" in res
    finally:
        db.close()


# ==============================================================================
# 8. Cross-Institution Borrower Registry View
# ==============================================================================

def test_cross_institution_registry_view(setup_phase5_data):
    token = setup_phase5_data["admin_token"]
    borrower = setup_phase5_data["borrower"]

    resp = client.get(
        f"/api/blockchain/borrower-check/{borrower.id}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "active_loans" in data
    assert "total_loans" in data
    assert "is_blacklisted" in data
