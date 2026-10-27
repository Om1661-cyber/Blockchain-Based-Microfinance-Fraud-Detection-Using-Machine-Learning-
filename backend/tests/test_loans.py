"""
Loan Application Submission & ML Evaluation Test Suite
======================================================
Tests all requirements for loan application submission:
1. Valid borrower loan submission (without borrower-entered credit history)
2. Missing authentication rejection (401)
3. Invalid payload rejection (422)
4. Invalid numeric values (e.g. negative income, age < 18)
5. Server-derived credit score and history verification
6. Database insertion into loan_applications
7. Automated ML fraud prediction creation into fraud_predictions
8. Response schema completeness (contains id, risk score, fraud prob)
9. Borrower ownership / isolation (borrower cannot view another borrower's loan)
10. Admin access to any loan application
11. List loans endpoint filtering by role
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
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.core.security import create_access_token

client = TestClient(app)


@pytest.fixture(scope="module")
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_users(db_session):
    # Borrower 1
    b1 = db_session.query(User).filter(User.email == "test_borrower_1@example.com").first()
    if not b1:
        b1 = User(
            name="Borrower One",
            email="test_borrower_1@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(b1)
        db_session.flush()

    # Borrower 2
    b2 = db_session.query(User).filter(User.email == "test_borrower_2@example.com").first()
    if not b2:
        b2 = User(
            name="Borrower Two",
            email="test_borrower_2@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(b2)
        db_session.flush()

    # Admin
    adm = db_session.query(User).filter(User.email == "test_loan_admin@example.com").first()
    if not adm:
        adm = User(
            name="Loan Admin",
            email="test_loan_admin@example.com",
            password_hash="fakehash",
            role=UserRole.ADMIN,
        )
        db_session.add(adm)
        db_session.flush()

    # Ensure b1 has a VERIFIED KYC profile
    p1 = db_session.query(BorrowerProfile).filter(BorrowerProfile.user_id == b1.id).first()
    if not p1:
        p1 = BorrowerProfile(
            user_id=b1.id,
            full_name_encrypted="enc_name_b1",
            phone_encrypted="enc_phone_b1",
            phone_hash="phone_hash_b1",
            national_id_hmac="id_hmac_b1",
            kyc_status=KYCStatus.VERIFIED,
        )
        db_session.add(p1)
    else:
        p1.kyc_status = KYCStatus.VERIFIED

    # Ensure b2 has a VERIFIED KYC profile
    p2 = db_session.query(BorrowerProfile).filter(BorrowerProfile.user_id == b2.id).first()
    if not p2:
        p2 = BorrowerProfile(
            user_id=b2.id,
            full_name_encrypted="enc_name_b2",
            phone_encrypted="enc_phone_b2",
            phone_hash="phone_hash_b2",
            national_id_hmac="id_hmac_b2",
            kyc_status=KYCStatus.VERIFIED,
        )
        db_session.add(p2)
    else:
        p2.kyc_status = KYCStatus.VERIFIED

    db_session.commit()
    db_session.refresh(b1)
    db_session.refresh(b2)
    db_session.refresh(adm)

    return {"b1": b1, "b2": b2, "admin": adm}


def test_01_missing_authentication_rejected():
    """Unauthenticated request to POST /api/loans/ must return 401."""
    payload = {
        "age": 30,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": 20000.0,
        "employment_type": "Salaried",
    }
    res = client.post("/api/loans/", json=payload)
    assert res.status_code == 401


def test_02_invalid_payload_validation(setup_users):
    """Payload with missing required fields or out-of-range values returns 422."""
    b1_id = setup_users["b1"].id
    token = create_access_token(subject=b1_id, role="BORROWER")

    # Underage borrower (<18)
    invalid_age = {
        "age": 16,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": 20000.0,
        "employment_type": "Salaried",
    }
    res = client.post("/api/loans/", json=invalid_age, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 422

    # Negative income
    invalid_income = {
        "age": 28,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": -5000.0,
        "employment_type": "Salaried",
    }
    res2 = client.post("/api/loans/", json=invalid_income, headers={"Authorization": f"Bearer {token}"})
    assert res2.status_code == 422

    # Negative loan amount
    invalid_amount = {
        "age": 28,
        "loan_amount": -1000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": 20000.0,
        "employment_type": "Salaried",
    }
    res3 = client.post("/api/loans/", json=invalid_amount, headers={"Authorization": f"Bearer {token}"})
    assert res3.status_code == 422


def test_03_successful_loan_submission_and_ml_prediction(setup_users, db_session):
    """Valid borrower submission inserts LoanApplication, runs ML inference, and creates FraudPrediction."""
    b1 = setup_users["b1"]
    token = create_access_token(subject=b1.id, role="BORROWER")

    # Borrower only supplies basic demographic and loan parameters
    payload = {
        "age": 32,
        "loan_amount": 50000.0,
        "loan_duration_months": 12,
        "purpose": "Dairy Equipment",
        "monthly_income": 28000.0,
        "employment_type": "Self-Employed",
    }

    res = client.post(
        "/api/loans/",
        json=payload,
        headers={"Authorization": f"Bearer {token}"},
    )

    assert res.status_code == 201
    data = res.json()

    # Verify response schema
    assert "id" in data
    assert data["user_id"] == b1.id
    assert data["loan_amount"] == 50000.0
    assert data["monthly_income"] == 28000.0
    assert data["purpose"] == "Dairy Equipment"
    assert data["status"] in ["APPROVED_FOR_PROCESSING", "MANUAL_REVIEW", "FRAUD_REVIEW", "PENDING"]

    # Verify credit history fields were computed server-side
    assert "credit_score" in data
    assert 300 <= data["credit_score"] <= 850
    assert "repayment_history" in data
    assert "previous_defaults" in data
    assert "existing_loans" in data

    # Verify fraud prediction was created and attached
    assert "fraud_prediction" in data
    assert data["fraud_prediction"] is not None
    pred = data["fraud_prediction"]
    assert "fraud_probability" in pred
    assert 0.0 <= pred["fraud_probability"] <= 1.0
    assert "risk_score" in pred
    assert 0.0 <= pred["risk_score"] <= 100.0
    assert pred["risk_level"] in ["LOW", "MEDIUM", "HIGH"]
    assert pred["model_version"] in ["fraud-model-v1", "fraud-model-v2"]

    # Verify row actually exists in PostgreSQL
    loan_db = db_session.query(LoanApplication).filter(LoanApplication.id == data["id"]).first()
    assert loan_db is not None
    assert loan_db.user_id == b1.id

    pred_db = db_session.query(FraudPrediction).filter(FraudPrediction.loan_application_id == data["id"]).first()
    assert pred_db is not None
    assert pred_db.loan_application_id == loan_db.id


def test_04_get_loan_by_id_and_ownership_isolation(setup_users):
    """Borrower 1 can view their own loan, but Borrower 2 gets 403 Forbidden."""
    b1 = setup_users["b1"]
    b2 = setup_users["b2"]
    admin = setup_users["admin"]

    token_b1 = create_access_token(subject=b1.id, role="BORROWER")
    token_b2 = create_access_token(subject=b2.id, role="BORROWER")
    token_admin = create_access_token(subject=admin.id, role="ADMIN")

    # Create a loan for Borrower 1
    payload = {
        "age": 40,
        "loan_amount": 30000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": 35000.0,
        "employment_type": "Salaried",
    }
    create_res = client.post(
        "/api/loans/",
        json=payload,
        headers={"Authorization": f"Bearer {token_b1}"},
    )
    assert create_res.status_code == 201
    loan_id = create_res.json()["id"]

    # Borrower 1 access -> 200 OK
    res_b1 = client.get(f"/api/loans/{loan_id}", headers={"Authorization": f"Bearer {token_b1}"})
    assert res_b1.status_code == 200
    assert res_b1.json()["id"] == loan_id

    # Borrower 2 access -> 403 Forbidden
    res_b2 = client.get(f"/api/loans/{loan_id}", headers={"Authorization": f"Bearer {token_b2}"})
    assert res_b2.status_code == 403

    # Admin access -> 200 OK
    res_admin = client.get(f"/api/loans/{loan_id}", headers={"Authorization": f"Bearer {token_admin}"})
    assert res_admin.status_code == 200
    assert res_admin.json()["id"] == loan_id


def test_05_list_loans_role_isolation(setup_users):
    """GET /api/loans/ returns only user's loans for borrower, and all loans for admin."""
    b1 = setup_users["b1"]
    admin = setup_users["admin"]

    token_b1 = create_access_token(subject=b1.id, role="BORROWER")
    token_admin = create_access_token(subject=admin.id, role="ADMIN")

    res_b1 = client.get("/api/loans/", headers={"Authorization": f"Bearer {token_b1}"})
    assert res_b1.status_code == 200
    b1_loans = res_b1.json()
    assert isinstance(b1_loans, list)
    assert all(loan["user_id"] == b1.id for loan in b1_loans)

    res_admin = client.get("/api/loans/", headers={"Authorization": f"Bearer {token_admin}"})
    assert res_admin.status_code == 200
    all_loans = res_admin.json()
    assert isinstance(all_loans, list)
    assert len(all_loans) >= len(b1_loans)


def test_06_fraud_prediction_endpoint(setup_users):
    """GET /api/fraud/{loan_id} returns ML fraud prediction details."""
    b1 = setup_users["b1"]
    token_b1 = create_access_token(subject=b1.id, role="BORROWER")

    loans_res = client.get("/api/loans/", headers={"Authorization": f"Bearer {token_b1}"})
    assert loans_res.status_code == 200
    loan_id = loans_res.json()[0]["id"]

    fraud_res = client.get(f"/api/fraud/{loan_id}", headers={"Authorization": f"Bearer {token_b1}"})
    assert fraud_res.status_code == 200
    data = fraud_res.json()
    assert data["loan_application_id"] == loan_id
    assert "fraud_probability" in data
    assert "risk_score" in data
    assert "risk_level" in data
    assert data["model_version"] in ["fraud-model-v1", "fraud-model-v2"]
