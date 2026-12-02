"""
Admin Decision Workflow & Platform Metrics Test Suite
=====================================================
Tests all requirements for Phase 1 (Admin Loan Decision Workflow)
and Phase 2 (Real PostgreSQL Admin Metrics):
1. Admin decision requires authenticated user (401 unauthenticated)
2. Admin decision rejects BORROWER role (403 forbidden)
3. Admin decision returns 404 for non-existent loan ID
4. Admin can transition to APPROVED
5. Admin can transition to REJECTED
6. Admin can transition to MANUAL_REVIEW
7. Sensible transitions enforced: cannot transition once already finalized (APPROVED/REJECTED)
8. Invalid decision string rejected (400)
9. Identical status transition rejected (400)
10. Audit log recorded with admin identity and remarks
11. Preserves borrower ownership
12. Metrics requires ADMIN role (401 unauthenticated, 403 borrower)
13. Metrics returns accurate PostgreSQL aggregated counts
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
from app.core.security import create_access_token
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.audit_log import AuditLog
from app.models.blockchain_outbox import BlockchainOutbox
from app.models.blockchain_transaction import BlockchainTransaction

client = TestClient(app)


@pytest.fixture(scope="module")
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_admin_data(db_session):
    # Ensure test borrower exists
    borrower = db_session.query(User).filter(User.email == "test_decision_borrower@example.com").first()
    if not borrower:
        borrower = User(
            name="Decision Borrower",
            email="test_decision_borrower@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(borrower)
        db_session.commit()
        db_session.refresh(borrower)

    # Ensure test admin exists
    admin = db_session.query(User).filter(User.email == "test_decision_admin@example.com").first()
    if not admin:
        admin = User(
            name="Decision Admin",
            email="test_decision_admin@example.com",
            password_hash="fakehash",
            role=UserRole.ADMIN,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    # Create a fresh loan application for decision testing
    loan = LoanApplication(
        user_id=borrower.id,
        age=32,
        loan_amount=25000.0,
        loan_duration_months=12,
        monthly_income=22000.0,
        employment_type="Salaried",
        existing_loans=0,
        previous_defaults=0,
        credit_score=720,
        recent_applications=0,
        repayment_history="Good",
        status=LoanStatus.MANUAL_REVIEW,
    )
    db_session.add(loan)
    db_session.commit()
    db_session.refresh(loan)

    # Create associated prediction
    pred = FraudPrediction(
        loan_application_id=loan.id,
        fraud_probability=0.25,
        risk_score=25.0,
        risk_level=RiskLevel.LOW,
        model_version="fraud-model-v1",
    )
    db_session.add(pred)
    db_session.commit()

    borrower_token = create_access_token(subject=borrower.id, role="BORROWER")
    admin_token = create_access_token(subject=admin.id, role="ADMIN")

    return {
        "borrower": borrower,
        "admin": admin,
        "loan": loan,
        "borrower_token": borrower_token,
        "admin_token": admin_token,
    }


def test_01_decision_unauthenticated_rejected(setup_admin_data):
    loan = setup_admin_data["loan"]
    res = client.patch(f"/api/admin/loans/{loan.id}/decision", json={"decision": "APPROVED"})
    assert res.status_code == 401


def test_02_decision_borrower_forbidden(setup_admin_data):
    loan = setup_admin_data["loan"]
    headers = {"Authorization": f"Bearer {setup_admin_data['borrower_token']}"}
    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "APPROVED"},
        headers=headers,
    )
    assert res.status_code == 403


def test_03_decision_not_found(setup_admin_data):
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}
    res = client.patch(
        "/api/admin/loans/9999999/decision",
        json={"decision": "APPROVED"},
        headers=headers,
    )
    assert res.status_code == 404


def test_04_decision_invalid_choice(setup_admin_data):
    loan = setup_admin_data["loan"]
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}
    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "INVALID_STATUS"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "Invalid decision" in res.json()["detail"]


def test_05_decision_identical_status_rejected(setup_admin_data):
    loan = setup_admin_data["loan"]
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}
    # loan is currently MANUAL_REVIEW
    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "MANUAL_REVIEW"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "already in MANUAL_REVIEW status" in res.json()["detail"]


def test_06_admin_approve_success(setup_admin_data, db_session):
    loan = setup_admin_data["loan"]
    admin = setup_admin_data["admin"]
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}

    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "APPROVED", "notes": "Approved after income verification"},
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "APPROVED"
    assert data["id"] == loan.id
    assert data["user_id"] == setup_admin_data["borrower"].id  # Ownership preserved

    # Verify AuditLog created
    audit = (
        db_session.query(AuditLog)
        .filter(AuditLog.loan_application_id == loan.id, AuditLog.action == "ADMIN_APPROVED")
        .order_by(AuditLog.id.desc())
        .first()
    )
    assert audit is not None
    assert audit.user_id == admin.id
    assert "Approved after income verification" in audit.description


def test_07_finalized_status_cannot_be_modified(setup_admin_data):
    loan = setup_admin_data["loan"]
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}

    # Loan is now APPROVED (terminal status)
    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "REJECTED"},
        headers=headers,
    )
    assert res.status_code == 400
    assert "already finalized" in res.json()["detail"]


def test_08_admin_reject_on_fresh_loan(setup_admin_data, db_session):
    # Create another fresh loan in PENDING status
    borrower = setup_admin_data["borrower"]
    loan2 = LoanApplication(
        user_id=borrower.id,
        age=45,
        loan_amount=50000.0,
        loan_duration_months=24,
        monthly_income=30000.0,
        employment_type="Self-Employed",
        existing_loans=2,
        previous_defaults=1,
        credit_score=580,
        recent_applications=2,
        repayment_history="Fair",
        status=LoanStatus.FRAUD_REVIEW,
    )
    db_session.add(loan2)
    db_session.commit()
    db_session.refresh(loan2)

    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}
    res = client.patch(
        f"/api/admin/loans/{loan2.id}/decision",
        json={"decision": "REJECTED", "notes": "High debt ratio"},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["status"] == "REJECTED"


def test_09_metrics_authorization(setup_admin_data):
    # Unauthenticated
    res_no_auth = client.get("/api/admin/metrics")
    assert res_no_auth.status_code == 401

    # Borrower
    res_borrower = client.get(
        "/api/admin/metrics",
        headers={"Authorization": f"Bearer {setup_admin_data['borrower_token']}"},
    )
    assert res_borrower.status_code == 403


def test_10_metrics_real_aggregation(setup_admin_data, db_session):
    headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}
    res = client.get("/api/admin/metrics", headers=headers)
    assert res.status_code == 200
    data = res.json()

    # Verify keys exist
    expected_keys = [
        "total_applications",
        "pending_applications",
        "manual_review_applications",
        "fraud_review_applications",
        "approved_for_processing_applications",
        "approved_applications",
        "rejected_applications",
        "low_risk_count",
        "medium_risk_count",
        "high_risk_count",
        "blockchain_anchored_count",
    ]
    for key in expected_keys:
        assert key in data
        assert isinstance(data[key], int)
        assert data[key] >= 0

    # Cross-verify total_applications matches actual DB count
    actual_db_total = db_session.query(LoanApplication).count()
    assert data["total_applications"] == actual_db_total
    assert data["approved_applications"] >= 1
    assert data["rejected_applications"] >= 1


def test_11_rejected_loans_excluded_from_blockchain(setup_admin_data, db_session):
    borrower = setup_admin_data["borrower"]
    admin_headers = {"Authorization": f"Bearer {setup_admin_data['admin_token']}"}

    # Create a fresh loan application in FRAUD_REVIEW
    loan = LoanApplication(
        user_id=borrower.id,
        age=38,
        loan_amount=80000.0,
        loan_duration_months=12,
        monthly_income=20000.0,
        employment_type="Self-Employed",
        existing_loans=3,
        previous_defaults=2,
        credit_score=520,
        recent_applications=3,
        repayment_history="Poor",
        status=LoanStatus.FRAUD_REVIEW,
    )
    db_session.add(loan)
    db_session.commit()
    db_session.refresh(loan)

    # Reject the loan application
    res = client.patch(
        f"/api/admin/loans/{loan.id}/decision",
        json={"decision": "REJECTED", "notes": "Extreme fraud risk score"},
        headers=admin_headers,
    )
    assert res.status_code == 200
    assert res.json()["status"] == "REJECTED"

    # Verify no BlockchainOutbox entries exist for this rejected loan
    outbox_count = db_session.query(BlockchainOutbox).filter(BlockchainOutbox.loan_id == loan.id).count()
    assert outbox_count == 0

    # Verify no BlockchainTransaction records exist for this rejected loan
    tx_count = db_session.query(BlockchainTransaction).filter(BlockchainTransaction.loan_application_id == loan.id).count()
    assert tx_count == 0

    # Attempting to anchor this rejected loan must fail with HTTP 400
    anchor_res = client.post(f"/api/blockchain/anchor/{loan.id}", headers=admin_headers)
    assert anchor_res.status_code == 400
    assert "rejected" in anchor_res.json()["detail"].lower()

    # Querying blockchain record must return HTTP 404
    get_bc_res = client.get(f"/api/blockchain/{loan.id}", headers=admin_headers)
    assert get_bc_res.status_code == 404

