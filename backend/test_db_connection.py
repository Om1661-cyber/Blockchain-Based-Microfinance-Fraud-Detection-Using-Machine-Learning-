"""
Database Connectivity and Schema Validation Suite
=================================================
Verifies connectivity across Python -> SQLAlchemy -> psycopg2 -> PostgreSQL,
inspects table definitions, foreign keys, indexes, and constraints without
inserting, updating, or deleting any records.
"""

import os
import sys

# Ensure backend path is in sys.path
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app.database.database import engine, Base
from app.core.config import settings
import app.models  # Registers all models
from sqlalchemy import inspect, text


def test_1_import_models():
    """TEST 1: Import all SQLAlchemy models."""
    from app.models import (
        User,
        LoanApplication,
        FraudPrediction,
        BlockchainTransaction,
        AuditLog,
    )
    assert User is not None
    assert LoanApplication is not None
    assert FraudPrediction is not None
    assert BlockchainTransaction is not None
    assert AuditLog is not None
    return True


def test_2_verify_base_metadata():
    """TEST 2: Verify Base.metadata contains all five domain tables."""
    expected_tables = {
        "users",
        "loan_applications",
        "fraud_predictions",
        "blockchain_transactions",
        "audit_logs",
    }
    actual_tables = set(Base.metadata.tables.keys())
    assert expected_tables.issubset(actual_tables), f"Missing tables: {expected_tables - actual_tables}"
    return True


def test_3_connect_postgres():
    """TEST 3: Connect to PostgreSQL database."""
    with engine.connect() as conn:
        db_name = conn.execute(text("SELECT current_database();")).scalar()
        assert db_name == "microfinance_fraud", f"Connected to unexpected database: {db_name}"
    return True


def test_4_and_5_verify_tables_exist():
    """TEST 5: Verify all tables exist in the database."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    required_tables = {
        "alembic_version",
        "users",
        "loan_applications",
        "fraud_predictions",
        "blockchain_transactions",
        "audit_logs",
    }
    assert required_tables.issubset(existing_tables), f"Missing tables in DB: {required_tables - existing_tables}"
    return True


def test_6_verify_foreign_keys():
    """TEST 6: Verify foreign keys are properly registered."""
    inspector = inspect(engine)
    
    # loan_applications -> users
    fks_loan = inspector.get_foreign_keys("loan_applications")
    user_fks = [fk for fk in fks_loan if fk["referred_table"] == "users"]
    assert len(user_fks) >= 1, "Missing foreign key: loan_applications -> users"

    # fraud_predictions -> loan_applications
    fks_fraud = inspector.get_foreign_keys("fraud_predictions")
    fraud_fks = [fk for fk in fks_fraud if fk["referred_table"] == "loan_applications"]
    assert len(fraud_fks) >= 1, "Missing foreign key: fraud_predictions -> loan_applications"

    # blockchain_transactions -> loan_applications
    fks_bc = inspector.get_foreign_keys("blockchain_transactions")
    bc_fks = [fk for fk in fks_bc if fk["referred_table"] == "loan_applications"]
    assert len(bc_fks) >= 1, "Missing foreign key: blockchain_transactions -> loan_applications"

    # audit_logs -> users & loan_applications
    fks_audit = inspector.get_foreign_keys("audit_logs")
    audit_user_fks = [fk for fk in fks_audit if fk["referred_table"] == "users"]
    audit_loan_fks = [fk for fk in fks_audit if fk["referred_table"] == "loan_applications"]
    assert len(audit_user_fks) >= 1, "Missing foreign key: audit_logs -> users"
    assert len(audit_loan_fks) >= 1, "Missing foreign key: audit_logs -> loan_applications"
    return True


def test_7_verify_indexes():
    """TEST 7: Verify required indexes exist on tables."""
    inspector = inspect(engine)
    
    # users.email unique index
    user_indexes = inspector.get_indexes("users")
    email_idx = [idx for idx in user_indexes if "email" in idx["column_names"]]
    assert len(email_idx) >= 1, "Missing index on users.email"

    # loan_applications indexes (user_id, status)
    loan_indexes = inspector.get_indexes("loan_applications")
    user_id_idx = [idx for idx in loan_indexes if "user_id" in idx["column_names"]]
    status_idx = [idx for idx in loan_indexes if "status" in idx["column_names"]]
    assert len(user_id_idx) >= 1, "Missing index on loan_applications.user_id"
    assert len(status_idx) >= 1, "Missing index on loan_applications.status"

    # fraud_predictions.loan_application_id
    fraud_indexes = inspector.get_indexes("fraud_predictions")
    fraud_loan_idx = [idx for idx in fraud_indexes if "loan_application_id" in idx["column_names"]]
    assert len(fraud_loan_idx) >= 1, "Missing index on fraud_predictions.loan_application_id"

    # blockchain_transactions (loan_application_id, transaction_hash)
    bc_indexes = inspector.get_indexes("blockchain_transactions")
    bc_loan_idx = [idx for idx in bc_indexes if "loan_application_id" in idx["column_names"]]
    bc_tx_idx = [idx for idx in bc_indexes if "transaction_hash" in idx["column_names"]]
    assert len(bc_loan_idx) >= 1, "Missing index on blockchain_transactions.loan_application_id"
    assert len(bc_tx_idx) >= 1, "Missing index on blockchain_transactions.transaction_hash"
    return True


def test_8_verify_check_constraints():
    """TEST 8: Verify important check constraints exist."""
    inspector = inspect(engine)
    loan_checks = inspector.get_check_constraints("loan_applications")
    loan_check_names = {c["name"] for c in loan_checks}
    expected_loan_checks = {
        "chk_loan_amount_positive",
        "chk_monthly_income_positive",
        "chk_loan_duration_positive",
        "chk_existing_loans_non_negative",
        "chk_previous_defaults_non_negative",
        "chk_recent_applications_non_negative",
        "chk_age_range",
        "chk_credit_score_range",
    }
    assert expected_loan_checks.issubset(loan_check_names), f"Missing loan constraints: {expected_loan_checks - loan_check_names}"

    fraud_checks = inspector.get_check_constraints("fraud_predictions")
    fraud_check_names = {c["name"] for c in fraud_checks}
    expected_fraud_checks = {
        "chk_fraud_prob_range",
        "chk_risk_score_range",
    }
    assert expected_fraud_checks.issubset(fraud_check_names), f"Missing fraud constraints: {expected_fraud_checks - fraud_check_names}"
    return True


def run_all_tests():
    tests = [
        ("TEST 1: Import all SQLAlchemy models", test_1_import_models),
        ("TEST 2: Verify Base.metadata contains all 5 tables", test_2_verify_base_metadata),
        ("TEST 3: Connect to PostgreSQL (microfinance_fraud)", test_3_connect_postgres),
        ("TEST 5: Verify all tables exist in PostgreSQL", test_4_and_5_verify_tables_exist),
        ("TEST 6: Verify foreign key relationships", test_6_verify_foreign_keys),
        ("TEST 7: Verify required indexes", test_7_verify_indexes),
        ("TEST 8: Verify database check constraints", test_8_verify_check_constraints),
    ]

    print("\n========================================================")
    print("      DATABASE CONNECTIVITY & SCHEMA VERIFICATION       ")
    print("========================================================")
    results = {}
    all_passed = True
    for name, test_func in tests:
        try:
            passed = test_func()
            status = "PASS" if passed else "FAIL"
        except Exception as e:
            status = f"FAIL: {e}"
            all_passed = False
        results[name] = status
        print(f"{name:<52}: {status}")

    print("========================================================\n")
    return all_passed


if __name__ == "__main__":
    success = run_all_tests()
    if not success:
        sys.exit(1)
