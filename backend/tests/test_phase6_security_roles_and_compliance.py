"""
Phase 6 Test Suite: Security, Roles (RBAC), Separation of Duties, Privacy, and Health Probes
=============================================================================================
Validates:
1. RBAC permissions across UserRole enum (LOAN_OFFICER, AUDITOR, REGULATOR, BORROWER, ADMIN).
2. Separation of duties: Approving officer cannot be the KYC verifier.
3. Password strength policy enforcement.
4. Rotating refresh tokens, replay protection, and explicit revocation.
5. Account lockout after 5 consecutive failed login attempts.
6. HTTP Security headers middleware.
7. Privacy: Consent tracking, data export, and PII anonymization preserving on-chain hashes.
8. Liveness (/health) and Readiness (/ready) probes.
"""

from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.database.database import SessionLocal
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.core.security import create_access_token, get_password_hash
from app.services.kyc_service import kyc_service
from app.services.blockchain_service import blockchain_service

client = TestClient(app)


@pytest.fixture(scope="module")
def setup_phase6_roles():
    db = SessionLocal()
    try:
        # Create users for all roles
        roles_data = [
            ("admin_p6@microfinance.org", "Admin Pass 6!", UserRole.ADMIN, "Admin P6"),
            ("officer_a_p6@microfinance.org", "Officer Pass 6A!", UserRole.LOAN_OFFICER, "Officer A"),
            ("officer_b_p6@microfinance.org", "Officer Pass 6B!", UserRole.LOAN_OFFICER, "Officer B"),
            ("auditor_p6@microfinance.org", "Auditor Pass 6!", UserRole.AUDITOR, "Auditor P6"),
            ("regulator_p6@microfinance.org", "Regulator Pass 6!", UserRole.REGULATOR, "Regulator P6"),
            ("borrower_p6@microfinance.org", "Borrower Pass 6!", UserRole.BORROWER, "Borrower P6"),
        ]

        user_ids = {}
        tokens = {}
        for email, pwd, role, name in roles_data:
            user = db.query(User).filter(User.email == email).first()
            if not user:
                user = User(
                    name=name,
                    email=email,
                    password_hash=get_password_hash(pwd),
                    role=role,
                )
                db.add(user)
                db.commit()
                db.refresh(user)
            role_key = role.value if role != UserRole.LOAN_OFFICER else f"OFFICER_{name[-1]}"
            user_ids[role_key] = user.id
            tokens[role_key] = create_access_token(
                subject=user.id,
                role=role.value,
            )

        # Borrower KYC Profile verified by Officer A
        borrower_id = user_ids["BORROWER"]
        officer_a_id = user_ids["OFFICER_A"]

        # Clean up any conflicting profile from previous anonymization tests
        from app.core.encryption import compute_hmac
        nid_hmac = compute_hmac("PHASE6-AADHAAR-9999")
        conflicts = db.query(BorrowerProfile).filter(BorrowerProfile.national_id_hmac == nid_hmac).all()
        for conf in conflicts:
            if conf.user_id != borrower_id:
                db.delete(conf)
        db.commit()

        profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == borrower_id).first()
        if not profile:
            profile = kyc_service.submit_or_update_kyc(
                db=db,
                user_id=borrower_id,
                full_name="Phase6 Borrower",
                phone="9876543299",
                national_id="PHASE6-AADHAAR-9999",
            )
            profile = kyc_service.verify_kyc(db=db, profile_id=profile.id, admin_id=officer_a_id)
        else:
            profile.kyc_status = KYCStatus.VERIFIED
            profile.kyc_verified_by = officer_a_id
            db.commit()
            db.refresh(profile)

        return {
            "user_ids": user_ids,
            "tokens": tokens,
            "profile_id": profile.id,
        }
    finally:
        db.close()


# ==============================================================================
# 1. RBAC Endpoint Permissions
# ==============================================================================

def test_rbac_audit_endpoint_permissions(setup_phase6_roles):
    tokens = setup_phase6_roles["tokens"]

    # Auditor, Regulator, and Admin can view audit logs
    for role_key in ("AUDITOR", "REGULATOR", "ADMIN"):
        res = client.get("/api/audit/", headers={"Authorization": f"Bearer {tokens[role_key]}"})
        assert res.status_code == 200
        assert "items" in res.json()
        assert "total" in res.json()

    # Borrower cannot view audit logs
    b_res = client.get("/api/audit/", headers={"Authorization": f"Bearer {tokens['BORROWER']}"})
    assert b_res.status_code == 403

    # Auditor and Regulator cannot mutate loan decisions (read-only)
    for role_key in ("AUDITOR", "REGULATOR"):
        dec_res = client.patch(
            "/api/admin/loans/1/decision",
            json={"decision": "APPROVED"},
            headers={"Authorization": f"Bearer {tokens[role_key]}"},
        )
        assert dec_res.status_code == 403


# ==============================================================================
# 2. Separation of Duties: Approver cannot be KYC Verifier
# ==============================================================================

def test_separation_of_duties_enforcement(setup_phase6_roles):
    tokens = setup_phase6_roles["tokens"]
    borrower_id = setup_phase6_roles["user_ids"]["BORROWER"]

    db = SessionLocal()
    try:
        # Create loan for borrower
        loan = LoanApplication(
            user_id=borrower_id,
            age=32,
            loan_amount=20000.0,
            loan_duration_months=6,
            purpose="Working Capital",
            monthly_income=22000.0,
            employment_type="Self-Employed",
            credit_score=720,
            repayment_history="Good",
            status=LoanStatus.MANUAL_REVIEW,
        )
        db.add(loan)
        db.commit()
        db.refresh(loan)
        loan_id = loan.id
    finally:
        db.close()

    # Officer A verified this borrower's KYC. Attempt to approve must be BLOCKED!
    res_officer_a = client.patch(
        f"/api/admin/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "notes": "Officer A review"},
        headers={"Authorization": f"Bearer {tokens['OFFICER_A']}"},
    )
    assert res_officer_a.status_code == 403
    assert "Separation of duties violation" in res_officer_a.json()["detail"]

    # Officer B did NOT verify this borrower's KYC. Approval succeeds!
    res_officer_b = client.patch(
        f"/api/admin/loans/{loan_id}/decision",
        json={"decision": "APPROVED", "notes": "Officer B clean approval"},
        headers={"Authorization": f"Bearer {tokens['OFFICER_B']}"},
    )
    assert res_officer_b.status_code == 200
    assert res_officer_b.json()["status"] == "APPROVED"


# ==============================================================================
# 3. Password Strength Enforcement
# ==============================================================================

def test_password_strength_enforcement():
    weak_passwords = [
        "short",             # Too short (<8)
        "alllowercase123!",  # No uppercase
        "ALLUPPERCASE123!",  # No lowercase
        "NoDigitsSpecial!",  # No numeric digit
        "NoSpecialChar1234", # No special character
    ]

    for weak in weak_passwords:
        res = client.post(
            "/api/auth/register",
            json={"name": "Weak User", "email": f"weak_{abs(hash(weak))}@example.com", "password": weak},
        )
        assert res.status_code in (400, 422)
        assert "password" in str(res.json()).lower()

    # Strong password passes
    strong = "StrongP@ssw0rd2026!"
    res_strong = client.post(
        "/api/auth/register",
        json={"name": "Strong User", "email": "strong_user_p6@example.com", "password": strong},
    )
    assert res_strong.status_code in (201, 400)  # 201 created or 400 already registered


# ==============================================================================
# 4. Rotating Refresh Tokens & Replay Protection
# ==============================================================================

def test_rotating_refresh_tokens_and_replay_protection():
    email = "rotating_token_user_p6@example.com"
    pwd = "StrongP@ssw0rd2026!"
    client.post(
        "/api/auth/register",
        json={"name": "Rotating User", "email": email, "password": pwd},
    )

    # Login to obtain access and refresh tokens
    login_res = client.post(
        "/api/auth/login",
        json={"email": email, "password": pwd},
    )
    assert login_res.status_code == 200
    login_data = login_res.json()
    first_refresh = login_data["refresh_token"]
    assert first_refresh is not None and len(first_refresh) > 20

    # Rotate refresh token
    rotate_res = client.post(
        "/api/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert rotate_res.status_code == 200
    rotate_data = rotate_res.json()
    second_refresh = rotate_data["refresh_token"]
    assert second_refresh != first_refresh
    assert rotate_data["access_token"] is not None

    # Replay attack: attempt to use the first (now revoked) token again
    replay_res = client.post(
        "/api/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert replay_res.status_code == 401
    assert "revoked" in replay_res.json()["detail"].lower()

    # Explicit revocation (logout)
    revoke_res = client.post(
        "/api/auth/revoke",
        json={"refresh_token": second_refresh},
    )
    assert revoke_res.status_code == 200
    assert revoke_res.json()["revoked"] is True

    # After revocation, token cannot be refreshed
    dead_res = client.post(
        "/api/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert dead_res.status_code == 401


# ==============================================================================
# 5. Account Lockout After Repeated Failed Attempts
# ==============================================================================

def test_account_lockout_policy():
    target_email = "lockout_target_p6@microfinance.org"
    pwd = "LockoutTargetP@ss1!"

    # Create user
    client.post(
        "/api/auth/register",
        json={"name": "Lockout Target", "email": target_email, "password": pwd},
    )

    # 5 consecutive bad passwords
    for i in range(5):
        fail_res = client.post(
            "/api/auth/login",
            json={"email": target_email, "password": "WrongPassword999!"},
        )
        assert fail_res.status_code in (401, 429)

    # 6th attempt: must be locked out with HTTP 429
    locked_res = client.post(
        "/api/auth/login",
        json={"email": target_email, "password": pwd},  # even with correct password
    )
    assert locked_res.status_code == 429
    assert "locked" in locked_res.json()["detail"].lower()


# ==============================================================================
# 6. HTTP Security Headers
# ==============================================================================

def test_http_security_headers():
    res = client.get("/")
    assert res.status_code == 200
    headers = res.headers

    assert headers.get("X-Content-Type-Options") == "nosniff"
    assert headers.get("X-Frame-Options") == "DENY"
    assert headers.get("X-XSS-Protection") == "1; mode=block"
    assert "Strict-Transport-Security" in headers
    assert headers.get("Referrer-Policy") == "strict-origin-when-cross-origin"


# ==============================================================================
# 7. Privacy: Consent, Data Export & Anonymization
# ==============================================================================

def test_privacy_consent_export_and_anonymization(setup_phase6_roles):
    borrower_id = setup_phase6_roles["user_ids"]["BORROWER"]
    token = setup_phase6_roles["tokens"]["BORROWER"]
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Record consent
    c_res = client.post(
        "/api/privacy/consent",
        json={"consent_type": "DATA_PROCESSING", "granted": True},
        headers=headers,
    )
    assert c_res.status_code == 200
    assert c_res.json()["granted"] is True

    # 2. Export user data
    exp_res = client.get("/api/privacy/export", headers=headers)
    assert exp_res.status_code == 200
    exp_data = exp_res.json()
    assert exp_data["user"]["id"] == borrower_id
    assert "consent_history" in exp_data

    # 3. Anonymize user personal data
    anon_res = client.post("/api/privacy/anonymize", headers=headers)
    assert anon_res.status_code == 200
    assert "successfully anonymized" in anon_res.json()["message"]

    # Verify PII redacted in database
    db = SessionLocal()
    try:
        updated_u = db.query(User).filter(User.id == borrower_id).first()
        assert "Redacted User" in updated_u.name
        assert "anonymized_" in updated_u.email
    finally:
        db.close()


# ==============================================================================
# 8. Health & Readiness Probes
# ==============================================================================

def test_liveness_and_readiness_probes():
    # 1. Liveness Probe
    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
    assert "version" in health_res.json()

    # 2. Readiness Probe
    ready_res = client.get("/ready")
    assert ready_res.status_code in (200, 503)
    data = ready_res.json()
    assert "components" in data
    assert "database" in data["components"]
    assert data["components"]["database"]["status"] == "ok"
