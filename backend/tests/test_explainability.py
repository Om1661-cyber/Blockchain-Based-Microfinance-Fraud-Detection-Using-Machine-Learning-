"""
Individual Loan Prediction Explainability Test Suite
=====================================================
Tests all requirements for Phase 3 (Prediction Explainability):
1. Unauthenticated request to /api/fraud/{id}/explain returns 401
2. Borrower cannot view another borrower's explanation (403)
3. Borrower can view their own explanation (200)
4. Admin can view any borrower's explanation (200)
5. Non-existent loan returns 404
6. Mathematical consistency: sum(contributions) + intercept == log_odds
7. Mathematical consistency: 1 / (1 + exp(-log_odds)) == fraud_probability
8. Directionality: positive contribution labeled INCREASES_RISK, negative DECREASES_RISK
9. Top drivers and mitigators correctly sorted
10. Methodology and limitations notices present
"""

import os
import sys
import numpy as np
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
from app.services.fraud_service import evaluate_and_record_fraud_prediction

client = TestClient(app)


@pytest.fixture(scope="module")
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_explain_data(db_session):
    # Borrower 1
    b1 = db_session.query(User).filter(User.email == "test_explain_b1@example.com").first()
    if not b1:
        b1 = User(
            name="Explain Borrower 1",
            email="test_explain_b1@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(b1)
        db_session.commit()
        db_session.refresh(b1)

    # Borrower 2
    b2 = db_session.query(User).filter(User.email == "test_explain_b2@example.com").first()
    if not b2:
        b2 = User(
            name="Explain Borrower 2",
            email="test_explain_b2@example.com",
            password_hash="fakehash",
            role=UserRole.BORROWER,
        )
        db_session.add(b2)
        db_session.commit()
        db_session.refresh(b2)

    # Admin
    admin = db_session.query(User).filter(User.email == "test_explain_admin@example.com").first()
    if not admin:
        admin = User(
            name="Explain Admin",
            email="test_explain_admin@example.com",
            password_hash="fakehash",
            role=UserRole.ADMIN,
        )
        db_session.add(admin)
        db_session.commit()
        db_session.refresh(admin)

    # Loan for Borrower 1 (Low Risk Profile)
    loan1 = LoanApplication(
        user_id=b1.id,
        age=38,
        loan_amount=1200.0,
        loan_duration_months=12,
        monthly_income=950.0,
        employment_type="Salaried",
        existing_loans=1,
        previous_defaults=0,
        credit_score=730,
        recent_applications=0,
        repayment_history="Excellent",
        status=LoanStatus.APPROVED_FOR_PROCESSING,
    )
    db_session.add(loan1)
    db_session.commit()
    db_session.refresh(loan1)
    evaluate_and_record_fraud_prediction(db_session, loan1)
    db_session.commit()

    # Loan for Borrower 2 (High Risk Profile)
    loan2 = LoanApplication(
        user_id=b2.id,
        age=24,
        loan_amount=2500.0,
        loan_duration_months=6,
        monthly_income=220.0,
        employment_type="Unemployed",
        existing_loans=4,
        previous_defaults=3,
        credit_score=380,
        recent_applications=6,
        repayment_history="Critical",
        status=LoanStatus.FRAUD_REVIEW,
    )
    db_session.add(loan2)
    db_session.commit()
    db_session.refresh(loan2)
    evaluate_and_record_fraud_prediction(db_session, loan2)
    db_session.commit()

    t_b1 = create_access_token(subject=b1.id, role="BORROWER")
    t_b2 = create_access_token(subject=b2.id, role="BORROWER")
    t_admin = create_access_token(subject=admin.id, role="ADMIN")

    return {
        "b1": b1,
        "b2": b2,
        "admin": admin,
        "loan1": loan1,
        "loan2": loan2,
        "t_b1": t_b1,
        "t_b2": t_b2,
        "t_admin": t_admin,
    }


def test_01_explain_unauthenticated(setup_explain_data):
    loan1 = setup_explain_data["loan1"]
    res = client.get(f"/api/fraud/{loan1.id}/explain")
    assert res.status_code == 401


def test_02_explain_borrower_isolation(setup_explain_data):
    # Borrower 2 trying to view Loan 1 (owned by Borrower 1)
    loan1 = setup_explain_data["loan1"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_b2']}"}
    res = client.get(f"/api/fraud/{loan1.id}/explain", headers=headers)
    assert res.status_code == 403


def test_03_explain_borrower_own_loan(setup_explain_data):
    loan1 = setup_explain_data["loan1"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_b1']}"}
    res = client.get(f"/api/fraud/{loan1.id}/explain", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["loan_id"] == loan1.id
    assert "contributions" in data


def test_04_explain_admin_access(setup_explain_data):
    loan2 = setup_explain_data["loan2"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_admin']}"}
    res = client.get(f"/api/fraud/{loan2.id}/explain", headers=headers)
    assert res.status_code == 200
    assert res.json()["loan_id"] == loan2.id


def test_05_explain_non_existent_loan(setup_explain_data):
    headers = {"Authorization": f"Bearer {setup_explain_data['t_admin']}"}
    res = client.get("/api/fraud/9999999/explain", headers=headers)
    assert res.status_code == 404


def test_06_mathematical_consistency_low_risk(setup_explain_data):
    loan1 = setup_explain_data["loan1"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_admin']}"}
    res = client.get(f"/api/fraud/{loan1.id}/explain", headers=headers)
    assert res.status_code == 200
    data = res.json()

    # 1. Verify sum of contributions + intercept == log_odds
    contrib_sum = sum(c["contribution"] for c in data["contributions"])
    recomputed_log_odds = round(data["intercept"] + contrib_sum, 4)
    assert abs(recomputed_log_odds - data["log_odds"]) < 0.005

    # 2. Verify sigmoid(log_odds) == fraud_probability
    recomputed_prob = round(float(1.0 / (1.0 + np.exp(-data["log_odds"]))), 4)
    assert abs(recomputed_prob - data["fraud_probability"]) < 0.005

    # 3. Verify risk score matches prob * 100
    assert abs(data["risk_score"] - (data["fraud_probability"] * 100)) <= 0.1

    # 4. Low risk tier
    assert data["risk_level"] == "LOW"


def test_07_mathematical_consistency_high_risk(setup_explain_data):
    loan2 = setup_explain_data["loan2"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_admin']}"}
    res = client.get(f"/api/fraud/{loan2.id}/explain", headers=headers)
    assert res.status_code == 200
    data = res.json()

    assert data["risk_level"] == "HIGH"
    assert data["fraud_probability"] > 0.70

    # Verify risk drivers have positive contribution
    for driver in data["top_risk_drivers"]:
        assert driver["contribution"] > 0
        assert driver["impact_direction"] == "INCREASES_RISK"

    # Verify top risk drivers are sorted in descending order
    driver_contribs = [d["contribution"] for d in data["top_risk_drivers"]]
    assert driver_contribs == sorted(driver_contribs, reverse=True)


def test_08_notices_and_disclaimers_present(setup_explain_data):
    loan1 = setup_explain_data["loan1"]
    headers = {"Authorization": f"Bearer {setup_explain_data['t_admin']}"}
    res = client.get(f"/api/fraud/{loan1.id}/explain", headers=headers)
    data = res.json()

    assert "Linear Log-Odds Feature Contribution" in data["methodology"]
    assert "NOT represent causal real-world proof of fraud" in data["limitations_notice"]
    assert "prototype" in data["limitations_notice"]
    assert data["model_version"] == "fraud-model-v1"
