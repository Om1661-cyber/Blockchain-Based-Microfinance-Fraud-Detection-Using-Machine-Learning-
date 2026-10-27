"""
End-to-End Application Lifecycle Workflow Test
==============================================
Executes the full end-to-end multi-step integration lifecycle:
  BORROWER LOGIN
  → SUBMIT LOAN APPLICATION
  → FASTAPI SCHEMA VALIDATION
  → POSTGRESQL TRANSACTION INSERT
  → AUTOMATED ML INFERENCE
  → FRAUD_PREDICTION DATABASE PERSISTENCE
  → ADMIN AUTHENTICATION
  → REVIEW APPLICATION & EXPLAINABILITY
  → ADMIN DECISION (APPROVE / REJECT)
  → AUDIT LOG EVENT PERSISTENCE
  → REGISTER CANONICAL HASH ON BLOCKCHAIN (ANVIL EVM)
  → CRYPTOGRAPHIC VERIFICATION AGAINST ON-CHAIN ANCHOR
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
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.audit_log import AuditLog
from app.core.security import get_password_hash

client = TestClient(app)


@pytest.fixture(scope="module")
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_e2e_users(db_session):
    # Borrower account with known credentials
    borrower_email = "e2e_borrower@example.com"
    borrower = db_session.query(User).filter(User.email == borrower_email).first()
    if not borrower:
        borrower = User(
            name="E2E Borrower",
            email=borrower_email,
            password_hash=get_password_hash("BorrowerSecret123"),
            role=UserRole.BORROWER,
        )
        db_session.add(borrower)

    # Admin account with known credentials
    admin_email = "e2e_admin@example.com"
    admin = db_session.query(User).filter(User.email == admin_email).first()
    if not admin:
        admin = User(
            name="E2E Admin",
            email=admin_email,
            password_hash=get_password_hash("AdminSecret123"),
            role=UserRole.ADMIN,
        )
        db_session.add(admin)

    db_session.commit()
    db_session.refresh(borrower)
    db_session.refresh(admin)

    return {"borrower": borrower, "admin": admin}


def test_complete_e2e_application_lifecycle(setup_e2e_users, db_session):
    # =========================================================================
    # STEP 1: BORROWER LOGIN
    # =========================================================================
    login_res = client.post(
        "/api/auth/login",
        json={"email": "e2e_borrower@example.com", "password": "BorrowerSecret123"},
    )
    assert login_res.status_code == 200
    borrower_token = login_res.json()["access_token"]
    borrower_headers = {"Authorization": f"Bearer {borrower_token}"}

    # =========================================================================
    # STEP 2 & 3: SUBMIT LOAN & VALIDATION & POSTGRESQL INSERT
    # =========================================================================
    loan_payload = {
        "age": 35,
        "loan_amount": 20000.0,
        "loan_duration_months": 12,
        "monthly_income": 18000.0,
        "employment_type": "Salaried",
        "existing_loans": 0,
        "previous_defaults": 0,
        "credit_score": 740,
        "recent_applications": 0,
        "repayment_history": "Excellent",
    }
    create_res = client.post("/api/loans/", json=loan_payload, headers=borrower_headers)
    assert create_res.status_code == 201
    loan_data = create_res.json()
    loan_id = loan_data["id"]
    assert loan_id > 0
    assert loan_data["loan_amount"] == 20000.0
    assert loan_data["status"] == "APPROVED_FOR_PROCESSING"

    # Verify directly in PostgreSQL
    db_loan = db_session.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    assert db_loan is not None
    assert db_loan.user_id == setup_e2e_users["borrower"].id

    # =========================================================================
    # STEP 4: AUTOMATED ML PREDICTION & FRAUD_PREDICTION PERSISTENCE
    # =========================================================================
    db_pred = db_session.query(FraudPrediction).filter(FraudPrediction.loan_application_id == loan_id).first()
    assert db_pred is not None
    assert db_pred.risk_level.value == "LOW"
    assert db_pred.fraud_probability < 0.30
    assert db_pred.risk_score < 30.0

    # =========================================================================
    # STEP 5: ADMIN LOGIN
    # =========================================================================
    admin_login_res = client.post(
        "/api/auth/login",
        json={"email": "e2e_admin@example.com", "password": "AdminSecret123"},
    )
    assert admin_login_res.status_code == 200
    admin_token = admin_login_res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # =========================================================================
    # STEP 6: ADMIN REVIEW APPLICATION & EXPLAINABILITY
    # =========================================================================
    review_res = client.get(f"/api/loans/{loan_id}", headers=admin_headers)
    assert review_res.status_code == 200
    assert review_res.json()["id"] == loan_id

    explain_res = client.get(f"/api/fraud/{loan_id}/explain", headers=admin_headers)
    assert explain_res.status_code == 200
    explain_data = explain_res.json()
    assert explain_data["loan_id"] == loan_id
    assert len(explain_data["contributions"]) > 0
    assert len(explain_data["top_risk_mitigators"]) > 0

    # =========================================================================
    # STEP 7: ADMIN MAKE DECISION (APPROVE)
    # =========================================================================
    decision_res = client.patch(
        f"/api/admin/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "notes": "E2E verification approved with clean record."},
        headers=admin_headers,
    )
    assert decision_res.status_code == 200
    assert decision_res.json()["status"] == "APPROVED"

    # Verify audit log in PostgreSQL
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.loan_application_id == loan_id, AuditLog.action == "ADMIN_APPROVED")
        .first()
    )
    assert audit is not None
    assert "E2E verification approved" in audit.description

    # =========================================================================
    # STEP 8: REGISTER CANONICAL HASH ON BLOCKCHAIN (ANVIL EVM)
    # =========================================================================
    register_res = client.post(f"/api/blockchain/register/{loan_id}", headers=admin_headers)
    assert register_res.status_code == 201
    bc_tx = register_res.json()
    assert bc_tx["transaction_hash"].startswith("0x")
    assert len(bc_tx["transaction_hash"]) == 66
    assert bc_tx["application_hash"].startswith("0x")

    # Verify PostgreSQL blockchain_transactions table
    tx_record = (
        db_session.query(BlockchainTransaction)
        .filter(BlockchainTransaction.loan_application_id == loan_id)
        .first()
    )
    assert tx_record is not None
    assert tx_record.transaction_hash == bc_tx["transaction_hash"]

    # =========================================================================
    # STEP 9: VERIFY APPLICATION INTEGRITY ON BLOCKCHAIN
    # =========================================================================
    # Borrower verifies own application
    verify_res = client.get(f"/api/blockchain/verify/{loan_id}", headers=borrower_headers)
    assert verify_res.status_code == 200
    verify_data = verify_res.json()
    assert verify_data["verified"] is True
    assert verify_data["loan_id"] == loan_id
    assert verify_data["computed_application_hash"] == verify_data["blockchain_application_hash"]
    assert "Tamper-evident verification PASSED" in verify_data["message"]
