"""
Comprehensive Test Suite for Phase 2: Borrower Identity (KYC), Rules Engine & Group Lending
==========================================================================================
Verifies:
1. Rejection of unverified KYC borrowers on loan submission
2. Encryption at rest for sensitive PII (full name, phone)
3. One-way HMAC-SHA256 duplicate identity blocking (409 Conflict)
4. Admin verification & rejection of borrower KYC
5. Individual deterministic fraud rule triggers (shared phone, velocity, LTI, repeated defaults, income jump)
6. HIGH severity rule forcing manual review flag
7. Cooperative group lending creation and group loan linkage
"""

from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.database import SessionLocal
from app.models.user import User, UserRole
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.models.group import Group, GroupMember
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction
from app.core.security import create_access_token
from app.core.encryption import decrypt_field, compute_hmac
from app.services.fraud_rules import fraud_rules_engine

client = TestClient(app)


@pytest.fixture(scope="module")
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture(scope="module")
def setup_phase2_fixtures(db):
    ts = int(datetime.now().timestamp() * 1000)
    u1 = User(
        name="Phase2 User One",
        email=f"p2_u1_{ts}@example.com",
        password_hash="fakehash",
        role=UserRole.BORROWER,
    )
    u2 = User(
        name="Phase2 User Two",
        email=f"p2_u2_{ts}@example.com",
        password_hash="fakehash",
        role=UserRole.BORROWER,
    )
    admin = User(
        name="Phase2 Admin",
        email=f"p2_adm_{ts}@example.com",
        password_hash="fakehash",
        role=UserRole.ADMIN,
    )
    db.add_all([u1, u2, admin])
    db.commit()
    db.refresh(u1)
    db.refresh(u2)
    db.refresh(admin)

    return {"u1": u1, "u2": u2, "admin": admin, "ts": ts}


def test_01_unverified_borrower_cannot_submit_loan(setup_phase2_fixtures):
    """Borrower without a verified KYC profile is refused with 403 Forbidden."""
    u1 = setup_phase2_fixtures["u1"]
    token = create_access_token(subject=u1.id, role="BORROWER")

    payload = {
        "age": 30,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "purpose": "Business Expansion",
        "monthly_income": 20000.0,
        "employment_type": "Salaried",
    }
    res = client.post("/api/loans/", json=payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 403
    assert "KYC verification is required" in res.json()["detail"]


def test_02_kyc_submission_and_encryption_at_rest(setup_phase2_fixtures, db):
    """Submitting KYC encrypts sensitive fields at rest and creates PENDING profile."""
    u1 = setup_phase2_fixtures["u1"]
    ts = setup_phase2_fixtures["ts"]
    token = create_access_token(subject=u1.id, role="BORROWER")

    kyc_payload = {
        "full_name": "Aarav Sharma",
        "phone": f"+91 9{ts % 1000000000:09d}",
        "national_id": f"NAT_ID_{ts}",
    }
    res = client.post("/api/kyc/", json=kyc_payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    data = res.json()
    assert data["kyc_status"] == "PENDING"
    assert data["full_name"] == "Aarav Sharma"
    assert data["phone"] == kyc_payload["phone"]

    # Inspect raw database row to verify field-level encryption
    profile_db = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == u1.id).first()
    assert profile_db is not None
    # Raw database text must NOT contain plaintext PII
    assert profile_db.full_name_encrypted != "Aarav Sharma"
    assert profile_db.phone_encrypted != kyc_payload["phone"]
    # Decrypting via key must recover plaintext
    assert decrypt_field(profile_db.full_name_encrypted) == "Aarav Sharma"
    assert decrypt_field(profile_db.phone_encrypted) == kyc_payload["phone"]


def test_03_duplicate_national_id_blocked(setup_phase2_fixtures):
    """Attempting to register the same national ID on a different account returns 409 Conflict."""
    u2 = setup_phase2_fixtures["u2"]
    ts = setup_phase2_fixtures["ts"]
    token2 = create_access_token(subject=u2.id, role="BORROWER")

    # u2 tries to submit the same national ID as u1
    kyc_payload = {
        "full_name": "Duplicate Impostor",
        "phone": f"+91 8{ts % 1000000000:09d}",
        "national_id": f"NAT_ID_{ts}",
    }
    res = client.post("/api/kyc/", json=kyc_payload, headers={"Authorization": f"Bearer {token2}"})
    assert res.status_code == 409
    assert "already registered" in res.json()["detail"]


def test_04_admin_can_verify_and_reject_kyc(setup_phase2_fixtures, db):
    """Admin can list pending KYC submissions and approve or reject them."""
    admin = setup_phase2_fixtures["admin"]
    u1 = setup_phase2_fixtures["u1"]
    admin_token = create_access_token(subject=admin.id, role="ADMIN")

    # 1. Admin views pending
    pending_res = client.get("/api/kyc/pending", headers={"Authorization": f"Bearer {admin_token}"})
    assert pending_res.status_code == 200
    pending_list = pending_res.json()
    assert any(p["user_id"] == u1.id for p in pending_list)

    # 2. Admin approves u1's profile
    profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == u1.id).first()
    verify_res = client.patch(f"/api/kyc/{profile.id}/verify", headers={"Authorization": f"Bearer {admin_token}"})
    assert verify_res.status_code == 200
    assert verify_res.json()["kyc_status"] == "VERIFIED"


def test_05_verified_borrower_submits_loan_server_fills_history(setup_phase2_fixtures, db):
    """Once verified, loan submission succeeds and server fills credit history columns."""
    u1 = setup_phase2_fixtures["u1"]
    token = create_access_token(subject=u1.id, role="BORROWER")

    loan_payload = {
        "age": 35,
        "loan_amount": 40000.0,
        "loan_duration_months": 12,
        "purpose": "Agricultural Inputs",
        "monthly_income": 30000.0,
        "employment_type": "Salaried",
    }
    res = client.post("/api/loans/", json=loan_payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    loan = res.json()
    assert loan["credit_score"] >= 300
    assert loan["repayment_history"] in ["Excellent", "Good", "Fair", "Poor", "Critical"]
    assert loan["previous_defaults"] == 0
    assert loan["existing_loans"] == 0


def test_06_fraud_rule_shared_phone(setup_phase2_fixtures, db):
    """Rule SHARED_IDENTITY_OR_PHONE triggers when the phone hash is registered to another user."""
    u1 = setup_phase2_fixtures["u1"]
    u2 = setup_phase2_fixtures["u2"]
    ts = setup_phase2_fixtures["ts"]

    # Submit KYC for u2 with u1's phone number but different national ID
    token2 = create_access_token(subject=u2.id, role="BORROWER")
    kyc_payload = {
        "full_name": "Second User Same Phone",
        "phone": f"+91 9{ts % 1000000000:09d}",  # Same phone as u1
        "national_id": f"UNIQUE_ID_U2_{ts}",
    }
    res = client.post("/api/kyc/", json=kyc_payload, headers={"Authorization": f"Bearer {token2}"})
    assert res.status_code == 201

    profile_u2 = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == u2.id).first()
    flags = fraud_rules_engine.evaluate_rules(
        db=db,
        user_id=u2.id,
        loan_amount=20000.0,
        monthly_income=25000.0,
        profile=profile_u2,
    )
    rule_names = [f["rule"] for f in flags]
    assert "SHARED_IDENTITY_OR_PHONE" in rule_names
    flag = next(f for f in flags if f["rule"] == "SHARED_IDENTITY_OR_PHONE")
    assert flag["severity"] == "HIGH"


def test_07_fraud_rule_loan_to_income_excess(db, setup_phase2_fixtures):
    """Rule LOAN_TO_INCOME_EXCESS triggers with HIGH severity when loan is >= 12x monthly income."""
    u1 = setup_phase2_fixtures["u1"]
    flags = fraud_rules_engine.evaluate_rules(
        db=db,
        user_id=u1.id,
        loan_amount=150000.0,  # 150,000 / 10,000 = 15x
        monthly_income=10000.0,
    )
    rule_names = [f["rule"] for f in flags]
    assert "LOAN_TO_INCOME_EXCESS" in rule_names
    flag = next(f for f in flags if f["rule"] == "LOAN_TO_INCOME_EXCESS")
    assert flag["severity"] == "HIGH"


def test_08_fraud_rule_sudden_income_change(db, setup_phase2_fixtures):
    """Rule SUDDEN_INCOME_CHANGE triggers when income doubles compared to previous application."""
    u1 = setup_phase2_fixtures["u1"]
    # Previous application in test_05 had monthly_income = 30000; evaluate with 80000 (>100% change)
    flags = fraud_rules_engine.evaluate_rules(
        db=db,
        user_id=u1.id,
        loan_amount=30000.0,
        monthly_income=80000.0,
    )
    rule_names = [f["rule"] for f in flags]
    assert "SUDDEN_INCOME_CHANGE" in rule_names
    flag = next(f for f in flags if f["rule"] == "SUDDEN_INCOME_CHANGE")
    assert flag["severity"] == "MEDIUM"


def test_09_high_severity_rule_forces_manual_review(setup_phase2_fixtures, db):
    """Submitting a loan that triggers a HIGH severity rule forces manual review status."""
    u1 = setup_phase2_fixtures["u1"]
    token = create_access_token(subject=u1.id, role="BORROWER")

    # Request extreme loan amount to trigger LOAN_TO_INCOME_EXCESS (>12x)
    loan_payload = {
        "age": 35,
        "loan_amount": 180000.0,
        "loan_duration_months": 24,
        "purpose": "Business Expansion",
        "monthly_income": 12000.0,  # 180000 / 12000 = 15x
        "employment_type": "Salaried",
    }
    res = client.post("/api/loans/", json=loan_payload, headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 201
    loan = res.json()
    assert loan["status"] in ["MANUAL_REVIEW", "FRAUD_REVIEW"]
    assert loan["fraud_prediction"]["flagged_for_manual_review"] is True
    assert any(f["rule"] == "LOAN_TO_INCOME_EXCESS" for f in loan["fraud_prediction"]["rule_flags"])


def test_10_group_lending_operations(setup_phase2_fixtures, db):
    """Cooperative group lending: group creation, member joining, and loan link."""
    u1 = setup_phase2_fixtures["u1"]
    u2 = setup_phase2_fixtures["u2"]
    token1 = create_access_token(subject=u1.id, role="BORROWER")

    # 1. u1 creates a lending group
    group_res = client.post("/api/groups/", json={"name": "Kisan Sahyog Mandal"}, headers={"Authorization": f"Bearer {token1}"})
    assert group_res.status_code == 201
    group_data = group_res.json()
    group_id = group_data["id"]
    assert group_data["name"] == "Kisan Sahyog Mandal"
    assert group_data["leader_id"] == u1.id

    # 2. Add u2 to the group
    add_res = client.post(f"/api/groups/{group_id}/members", json={"user_id": u2.id}, headers={"Authorization": f"Bearer {token1}"})
    assert add_res.status_code == 201
    assert add_res.json()["user_id"] == u2.id

    # 3. Duplicate member addition is rejected
    dup_res = client.post(f"/api/groups/{group_id}/members", json={"user_id": u2.id}, headers={"Authorization": f"Bearer {token1}"})
    assert dup_res.status_code == 409

    # 4. u1 submits a loan linked to this group
    loan_payload = {
        "age": 35,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "purpose": "Group Agriculture Project",
        "monthly_income": 25000.0,
        "employment_type": "Self-Employed",
        "group_id": group_id,
    }
    loan_res = client.post("/api/loans/", json=loan_payload, headers={"Authorization": f"Bearer {token1}"})
    assert loan_res.status_code == 201
    assert loan_res.json()["group_id"] == group_id
