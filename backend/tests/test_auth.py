"""
Phase 5 Authentication & Authorization Test Suite
=================================================
Tests all 16 required security and authentication specifications:
1. Successful registration
2. Duplicate email rejection
3. Invalid registration data validation
4. Successful login
5. Wrong password rejection
6. Non-existent email rejection
7. Missing JWT rejection
8. Invalid/tampered JWT rejection
9. Expired JWT rejection
10. GET /api/auth/me profile retrieval
11. BORROWER role assignment
12. ADMIN role verification
13. BORROWER denied ADMIN-only endpoint (403 Forbidden)
14. Passwords stored exclusively as bcrypt hashes
15. Password hashes omitted from all API responses
16. Authentication audit log emission and integrity
"""

from datetime import datetime, timedelta, timezone
import os
import sys
import pytest
from fastapi.testclient import TestClient

# Ensure backend root is discoverable
BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.main import app
from app.database.database import SessionLocal
from app.models.user import User, UserRole
from app.models.audit_log import AuditLog
from app.core.security import create_access_token, verify_password

client = TestClient(app)

# Test user credentials
TEST_BORROWER_NAME = "Alice Borrower"
TEST_BORROWER_EMAIL = "alice.borrower@example.com"
TEST_BORROWER_PASSWORD = "ValidBorrowerPass123!"

TEST_ADMIN_NAME = "Bob Administrator"
TEST_ADMIN_EMAIL = "bob.admin@example.com"
TEST_ADMIN_PASSWORD = "ValidAdminPass123!"


@pytest.fixture(scope="module", autouse=True)
def clean_test_users():
    """Cleans up test records before and after test module runs."""
    db = SessionLocal()
    try:
        # Delete existing test users if any
        test_emails = [TEST_BORROWER_EMAIL, TEST_ADMIN_EMAIL, "duplicate@example.com"]
        users = db.query(User).filter(User.email.in_(test_emails)).all()
        for u in users:
            db.delete(u)
        db.commit()
    finally:
        db.close()
    yield
    # Teardown
    db = SessionLocal()
    try:
        users = db.query(User).filter(User.email.in_(test_emails)).all()
        for u in users:
            db.delete(u)
        db.commit()
    finally:
        db.close()


def test_1_successful_registration():
    """1. Successful registration creates a BORROWER account and returns a token."""
    payload = {
        "name": TEST_BORROWER_NAME,
        "email": TEST_BORROWER_EMAIL,
        "password": TEST_BORROWER_PASSWORD,
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["role"] == "BORROWER"
    assert data["email"] == TEST_BORROWER_EMAIL
    assert data["name"] == TEST_BORROWER_NAME
    assert "password" not in data
    assert "password_hash" not in data


def test_2_duplicate_email():
    """2. Duplicate email is rejected with HTTP 400 Bad Request."""
    payload = {
        "name": "Another Person",
        "email": TEST_BORROWER_EMAIL,
        "password": "DifferentPassword123!",
    }
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 400
    assert "Email already registered" in response.json()["detail"]


def test_3_invalid_registration_data():
    """3. Invalid data (short password, malformed email) is rejected with HTTP 422."""
    # Too short password (< 8 chars)
    bad_password = {
        "name": "Short Pwd",
        "email": "short@example.com",
        "password": "short",
    }
    res1 = client.post("/api/auth/register", json=bad_password)
    assert res1.status_code == 422

    # Malformed email
    bad_email = {
        "name": "Bad Email",
        "email": "not-an-email",
        "password": "ValidPassword123!",
    }
    res2 = client.post("/api/auth/register", json=bad_email)
    assert res2.status_code == 422


def test_4_successful_login():
    """4. Successful login returns JWT access token."""
    payload = {
        "email": TEST_BORROWER_EMAIL,
        "password": TEST_BORROWER_PASSWORD,
    }
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["role"] == "BORROWER"
    assert data["email"] == TEST_BORROWER_EMAIL


def test_5_wrong_password():
    """5. Wrong password returns HTTP 401 Unauthorized without revealing details."""
    payload = {
        "email": TEST_BORROWER_EMAIL,
        "password": "IncorrectPassword999!",
    }
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 401
    assert "Invalid credentials" in response.json()["detail"]


def test_6_non_existent_email():
    """6. Non-existent email returns HTTP 401 with generic message."""
    payload = {
        "email": "does.not.exist@example.com",
        "password": "SomePassword123!",
    }
    response = client.post("/api/auth/login", json=payload)
    assert response.status_code == 401
    assert "Invalid credentials" in response.json()["detail"]


def test_7_missing_jwt():
    """7. Accessing protected endpoint without JWT returns HTTP 401."""
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_8_invalid_jwt():
    """8. Accessing protected endpoint with malformed/invalid JWT returns HTTP 401."""
    headers = {"Authorization": "Bearer forged.invalid.token"}
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 401


def test_9_expired_jwt():
    """9. Expired JWT is rejected with HTTP 401."""
    # Generate token expired 1 hour ago
    expired_token = create_access_token(
        subject="1",
        role="BORROWER",
        expires_delta=timedelta(hours=-1),
    )
    headers = {"Authorization": f"Bearer {expired_token}"}
    response = client.get("/api/auth/me", headers=headers)
    assert response.status_code == 401
    assert "expired" in response.json()["detail"].lower()


def test_10_get_me_with_valid_jwt():
    """10. GET /api/auth/me returns current user profile."""
    # Login to acquire token
    login_res = client.post(
        "/api/auth/login",
        json={"email": TEST_BORROWER_EMAIL, "password": TEST_BORROWER_PASSWORD},
    )
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_res = client.get("/api/auth/me", headers=headers)
    assert me_res.status_code == 200
    data = me_res.json()
    assert data["email"] == TEST_BORROWER_EMAIL
    assert data["name"] == TEST_BORROWER_NAME
    assert data["role"] == "BORROWER"
    assert "id" in data
    assert "created_at" in data


def test_11_borrower_role():
    """11. Verifies that public registration assigns UserRole.BORROWER."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == TEST_BORROWER_EMAIL).first()
        assert user is not None
        assert user.role == UserRole.BORROWER
    finally:
        db.close()


def test_12_admin_role():
    """12. Verifies that an ADMIN account can be provisioned and authenticated."""
    from app.services.auth_service import create_user
    from app.schemas.auth import UserRegisterRequest

    db = SessionLocal()
    try:
        admin_in = UserRegisterRequest(
            name=TEST_ADMIN_NAME,
            email=TEST_ADMIN_EMAIL,
            password=TEST_ADMIN_PASSWORD,
        )
        admin_user = create_user(db, admin_in, role=UserRole.ADMIN)
        assert admin_user.role == UserRole.ADMIN
    finally:
        db.close()

    # Login as admin
    login_res = client.post(
        "/api/auth/login",
        json={"email": TEST_ADMIN_EMAIL, "password": TEST_ADMIN_PASSWORD},
    )
    assert login_res.status_code == 200
    admin_token = login_res.json()["access_token"]
    assert login_res.json()["role"] == "ADMIN"

    # Access admin-protected endpoint
    headers = {"Authorization": f"Bearer {admin_token}"}
    admin_check_res = client.get("/api/auth/admin-check", headers=headers)
    assert admin_check_res.status_code == 200
    assert admin_check_res.json()["role"] == "ADMIN"


def test_13_borrower_denied_admin_access():
    """13. BORROWER is denied access to ADMIN-only endpoint with HTTP 403 Forbidden."""
    # Login as borrower
    login_res = client.post(
        "/api/auth/login",
        json={"email": TEST_BORROWER_EMAIL, "password": TEST_BORROWER_PASSWORD},
    )
    borrower_token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {borrower_token}"}

    # Attempt to access ADMIN-only endpoint
    response = client.get("/api/auth/admin-check", headers=headers)
    assert response.status_code == 403
    assert "Access denied" in response.json()["detail"]


def test_14_password_stored_as_hash():
    """14. Verifies passwords in PostgreSQL are bcrypt hashes and never plaintext."""
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == TEST_BORROWER_EMAIL).first()
        assert user is not None
        assert user.password_hash != TEST_BORROWER_PASSWORD
        assert user.password_hash.startswith("$2b$")
        assert verify_password(TEST_BORROWER_PASSWORD, user.password_hash)
    finally:
        db.close()


def test_15_password_hash_not_in_responses():
    """15. Verifies password_hash is strictly absent from all endpoint responses."""
    # Register response check
    reg_payload = {
        "name": "Leak Check User",
        "email": "duplicate@example.com",
        "password": "SecurePassword123!",
    }
    reg_res = client.post("/api/auth/register", json=reg_payload)
    assert "password_hash" not in reg_res.text
    assert "SecurePassword123!" not in reg_res.text

    # Login response check
    login_res = client.post(
        "/api/auth/login",
        json={"email": "duplicate@example.com", "password": "SecurePassword123!"},
    )
    assert "password_hash" not in login_res.text
    assert "SecurePassword123!" not in login_res.text

    # /me response check
    token = login_res.json()["access_token"]
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert "password_hash" not in me_res.text
    assert "SecurePassword123!" not in me_res.text


def test_16_authentication_audit_logs():
    """16. Verifies audit_logs records USER_REGISTERED, LOGIN_SUCCESS, and LOGIN_FAILED events."""
    db = SessionLocal()
    try:
        # Check that USER_REGISTERED was recorded
        reg_audits = (
            db.query(AuditLog)
            .filter(AuditLog.action == "USER_REGISTERED")
            .order_by(AuditLog.id.desc())
            .all()
        )
        assert len(reg_audits) >= 1

        # Check that LOGIN_SUCCESS was recorded
        login_success_audits = (
            db.query(AuditLog)
            .filter(AuditLog.action == "LOGIN_SUCCESS")
            .order_by(AuditLog.id.desc())
            .all()
        )
        assert len(login_success_audits) >= 1

        # Check that LOGIN_FAILED was recorded
        login_failed_audits = (
            db.query(AuditLog)
            .filter(AuditLog.action == "LOGIN_FAILED")
            .order_by(AuditLog.id.desc())
            .all()
        )
        assert len(login_failed_audits) >= 1

        # Confirm no passwords or tokens were leaked into description
        for audit in reg_audits + login_success_audits + login_failed_audits:
            assert TEST_BORROWER_PASSWORD not in audit.description
            assert "Bearer" not in audit.description
    finally:
        db.close()


def run_all_tests_standalone():
    """Runs all 16 tests sequentially and prints formatted report."""
    tests = [
        ("TEST 1: Successful Registration", test_1_successful_registration),
        ("TEST 2: Duplicate Email Rejection", test_2_duplicate_email),
        ("TEST 3: Invalid Registration Data Validation", test_3_invalid_registration_data),
        ("TEST 4: Successful Login", test_4_successful_login),
        ("TEST 5: Wrong Password Rejection", test_5_wrong_password),
        ("TEST 6: Non-Existent Email Rejection", test_6_non_existent_email),
        ("TEST 7: Missing JWT Rejection", test_7_missing_jwt),
        ("TEST 8: Invalid/Forged JWT Rejection", test_8_invalid_jwt),
        ("TEST 9: Expired JWT Rejection", test_9_expired_jwt),
        ("TEST 10: GET /api/auth/me Profile Retrieval", test_10_get_me_with_valid_jwt),
        ("TEST 11: BORROWER Role Default Assignment", test_11_borrower_role),
        ("TEST 12: ADMIN Role Provisioning & Verification", test_12_admin_role),
        ("TEST 13: BORROWER Denied ADMIN-Only Access (403)", test_13_borrower_denied_admin_access),
        ("TEST 14: Password Stored as Bcrypt Hash", test_14_password_stored_as_hash),
        ("TEST 15: Password Hash Omitted from Responses", test_15_password_hash_not_in_responses),
        ("TEST 16: Authentication Audit Logs Emitted", test_16_authentication_audit_logs),
    ]

    print("\n========================================================")
    print("        PHASE 5 AUTHENTICATION & RBAC TEST SUITE        ")
    print("========================================================")

    # Initialize fixture
    db = SessionLocal()
    test_emails = [TEST_BORROWER_EMAIL, TEST_ADMIN_EMAIL, "duplicate@example.com"]
    users = db.query(User).filter(User.email.in_(test_emails)).all()
    for u in users:
        db.delete(u)
    db.commit()
    db.close()

    all_passed = True
    for name, func in tests:
        try:
            func()
            print(f"{name:<52}: PASS")
        except Exception as e:
            all_passed = False
            print(f"{name:<52}: FAIL ({e})")

    # Cleanup
    db = SessionLocal()
    users = db.query(User).filter(User.email.in_(test_emails)).all()
    for u in users:
        db.delete(u)
    db.commit()
    db.close()

    print("========================================================\n")
    return all_passed


if __name__ == "__main__":
    success = run_all_tests_standalone()
    if not success:
        sys.exit(1)
