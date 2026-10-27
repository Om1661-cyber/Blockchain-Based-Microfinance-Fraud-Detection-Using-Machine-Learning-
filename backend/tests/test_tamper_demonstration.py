"""
Blockchain Tampering Demonstration Test Suite
=============================================
Demonstrates the cryptographic tamper-evident verification model:
1. Register an application's canonical SHA-256 hash on-chain (Anvil EVM).
2. Verify the unchanged application off-chain vs on-chain -> verified=True.
3. Simulate off-chain tampering by modifying an included canonical field
   in PostgreSQL (e.g., loan_amount or credit_score).
4. Recalculate hash and verify -> verified=False (tamper detected).
5. Restore the original value in the database.
6. Verify again -> verified=True.
7. Verify that other unchanged applications continue to pass verification.

Academic / Security Note:
A matching cryptographic hash mathematically proves data consistency with the
state previously anchored to the blockchain. It proves the record was not altered
retroactively in PostgreSQL; it does not prove that the borrower's self-reported
financial figures were truthful in real life.
"""

import os
import sys
import pytest
from fastapi.testclient import TestClient

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.main import app
from app.database.database import SessionLocal
from app.core.security import create_access_token, generate_canonical_application_hash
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

TAMPER_DEMO_LOAN_ID = get_fresh_loan_id(9910)
CONTROL_LOAN_ID = get_fresh_loan_id(TAMPER_DEMO_LOAN_ID + 1)


@pytest.fixture(scope="module")
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_tamper_fixtures(db_session):
    # Admin for verification calls
    admin = db_session.query(User).filter(User.email == "test_tamper_admin@example.com").first()
    if not admin:
        admin = User(
            name="Tamper Admin",
            email="test_tamper_admin@example.com",
            password_hash="fakehash",
            role=UserRole.ADMIN,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    # Clean up prior run artifacts for repeatable execution
    for target_id in (TAMPER_DEMO_LOAN_ID, CONTROL_LOAN_ID):
        db_session.query(BlockchainTransaction).filter(
            BlockchainTransaction.loan_application_id == target_id
        ).delete(synchronize_session=False)
        db_session.query(FraudPrediction).filter(
            FraudPrediction.loan_application_id == target_id
        ).delete(synchronize_session=False)
        db_session.query(LoanApplication).filter(
            LoanApplication.id == target_id
        ).delete(synchronize_session=False)
    db_session.commit()

    # 1. Target Loan for Tampering Demonstration
    tamper_loan = LoanApplication(
        id=TAMPER_DEMO_LOAN_ID,
        user_id=admin.id,
        age=30,
        loan_amount=15000.0,
        loan_duration_months=12,
        monthly_income=14000.0,
        employment_type="Salaried",
        existing_loans=0,
        previous_defaults=0,
        credit_score=710,
        recent_applications=0,
        repayment_history="Good",
        status=LoanStatus.APPROVED,
    )
    db_session.add(tamper_loan)
    db_session.flush()

    pred1 = FraudPrediction(
        loan_application_id=tamper_loan.id,
        fraud_probability=0.18,
        risk_score=18.0,
        risk_level=RiskLevel.LOW,
        model_version="fraud-model-v1",
    )
    db_session.add(pred1)

    # 2. Control Loan (Unchanged throughout all tests)
    control_loan = LoanApplication(
        id=CONTROL_LOAN_ID,
        user_id=admin.id,
        age=42,
        loan_amount=30000.0,
        loan_duration_months=18,
        monthly_income=28000.0,
        employment_type="Salaried",
        existing_loans=1,
        previous_defaults=0,
        credit_score=760,
        recent_applications=0,
        repayment_history="Excellent",
        status=LoanStatus.APPROVED,
    )
    db_session.add(control_loan)
    db_session.flush()

    pred2 = FraudPrediction(
        loan_application_id=control_loan.id,
        fraud_probability=0.12,
        risk_score=12.0,
        risk_level=RiskLevel.LOW,
        model_version="fraud-model-v1",
    )
    db_session.add(pred2)
    db_session.commit()

    db_session.refresh(tamper_loan)
    db_session.refresh(control_loan)

    token = create_access_token(subject=admin.id, role="ADMIN")
    headers = {"Authorization": f"Bearer {token}"}

    return {
        "admin": admin,
        "tamper_loan": tamper_loan,
        "control_loan": control_loan,
        "headers": headers,
    }


def test_01_anchor_both_applications_on_chain(setup_tamper_fixtures):
    """Anchors canonical hashes for both tamper target and control loans on Anvil."""
    headers = setup_tamper_fixtures["headers"]

    # Register tamper target
    res1 = client.post(f"/api/blockchain/register/{TAMPER_DEMO_LOAN_ID}", headers=headers)
    assert res1.status_code == 201
    assert res1.json()["transaction_hash"].startswith("0x")

    # Register control
    res2 = client.post(f"/api/blockchain/register/{CONTROL_LOAN_ID}", headers=headers)
    assert res2.status_code == 201
    assert res2.json()["transaction_hash"].startswith("0x")


def test_02_verify_original_unchanged_applications(setup_tamper_fixtures):
    """Verifies that both applications pass cryptographic verification before any modification."""
    headers = setup_tamper_fixtures["headers"]

    res1 = client.get(f"/api/blockchain/verify/{TAMPER_DEMO_LOAN_ID}", headers=headers)
    assert res1.status_code == 200
    assert res1.json()["verified"] is True
    assert "Tamper-evident verification PASSED" in res1.json()["message"]

    res2 = client.get(f"/api/blockchain/verify/{CONTROL_LOAN_ID}", headers=headers)
    assert res2.status_code == 200
    assert res2.json()["verified"] is True


def test_03_simulate_tampering_and_detect_mismatch(setup_tamper_fixtures, db_session):
    """
    Simulates malicious modification of an off-chain canonical field in PostgreSQL.
    Verifies that the API immediately flags a cryptographic mismatch (tampering detected).
    """
    headers = setup_tamper_fixtures["headers"]

    # 1. Maliciously modify loan_amount off-chain in PostgreSQL from 15000 to 95000
    loan = db_session.query(LoanApplication).filter_by(id=TAMPER_DEMO_LOAN_ID).first()
    original_amount = loan.loan_amount
    loan.loan_amount = 95000.0  # Unauthorized retroactive alteration
    db_session.commit()

    # 2. Recompute hash manually and confirm it differs from original
    new_computed_hash = generate_canonical_application_hash(loan, loan.fraud_prediction)

    # 3. Call the verification endpoint
    res_tampered = client.get(f"/api/blockchain/verify/{TAMPER_DEMO_LOAN_ID}", headers=headers)
    assert res_tampered.status_code == 200
    data = res_tampered.json()

    # 4. Assert verification failed
    assert data["verified"] is False
    assert data["computed_application_hash"] == new_computed_hash
    assert data["computed_application_hash"] != data["blockchain_application_hash"]
    assert "does not match the hash recorded on the blockchain" in data["message"]

    # 5. Restore the original database value
    loan.loan_amount = original_amount
    db_session.commit()


def test_04_verify_restoration_passes(setup_tamper_fixtures):
    """Verifies that restoring the original off-chain database value returns verified=True."""
    headers = setup_tamper_fixtures["headers"]

    res = client.get(f"/api/blockchain/verify/{TAMPER_DEMO_LOAN_ID}", headers=headers)
    assert res.status_code == 200
    assert res.json()["verified"] is True
    assert "Tamper-evident verification PASSED" in res.json()["message"]


def test_05_control_application_remained_untouched(setup_tamper_fixtures):
    """Confirms that the control loan application remained untouched and still passes verification."""
    headers = setup_tamper_fixtures["headers"]

    res = client.get(f"/api/blockchain/verify/{CONTROL_LOAN_ID}", headers=headers)
    assert res.status_code == 200
    assert res.json()["verified"] is True
