"""
Phase 3 ML Pipeline, Governance, Calibration & Fairness Test Suite
=================================================================
Validates all Phase 3 specifications:
  1. Calibrated credit default risk probability
  2. Unsupervised Isolation Forest behavioral anomaly score
  3. Cost matrix threshold optimization and dynamic threshold resolution
  4. Demographic fairness audit (Equal Credit Opportunity Act Four-Fifths rule)
  5. Distribution drift monitoring (Population Stability Index)
  6. Model governance SHA-256 hashes persisted in database
  7. External held-out validation on shifted distribution
"""

import os
import sys
import json
import pytest
import pandas as pd
from datetime import datetime, timezone
from fastapi.testclient import TestClient

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.main import app
from app.core.config import settings
from app.database.database import SessionLocal
from app.models.user import User, UserRole
from app.models.loan import LoanApplication, LoanStatus
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from ml.config import (
    MODEL_FILE,
    METADATA_FILE,
    ANOMALY_MODEL_FILE,
    FAIRNESS_REPORT_FILE,
    DRIFT_REPORT_FILE,
    EXTERNAL_VALIDATION_FILE,
    MODEL_VERSION,
)
from ml.predict import predict_fraud_risk, load_metadata
from ml.anomaly import predict_anomaly_score
from ml.monitor import calculate_psi

client = TestClient(app)


def test_01_model_metadata_governance_hashes():
    """Validates that model_metadata.json contains valid sha256 hashes and versioning."""
    assert os.path.exists(METADATA_FILE), f"Missing metadata file: {METADATA_FILE}"
    with open(METADATA_FILE, "r", encoding="utf-8") as f:
        meta = json.load(f)

    assert meta["model_version"] == "fraud-model-v2"
    assert "model_hash" in meta and len(meta["model_hash"]) == 64
    assert "dataset_hash" in meta and len(meta["dataset_hash"]) == 64
    assert "anomaly_model_hash" in meta and len(meta["anomaly_model_hash"]) == 64


def test_02_cost_matrix_thresholds_configured():
    """Validates cost matrix threshold optimization and dynamic settings loading."""
    meta = load_metadata()
    assert "cost_matrix" in meta
    cost_matrix = meta["cost_matrix"]
    assert cost_matrix["cost_false_negative_inr"] > cost_matrix["cost_false_positive_inr"]

    # Verify settings reads from metadata
    assert settings.effective_risk_threshold_low == cost_matrix["threshold_low"]
    assert settings.effective_risk_threshold_high == cost_matrix["threshold_high"]
    assert settings.effective_risk_threshold_low < settings.effective_risk_threshold_high


def test_03_dual_stage_prediction_outputs():
    """Validates that predict_fraud_risk returns credit risk, anomaly score, and composite score."""
    sample_app = {
        "age": 35,
        "monthly_income": 30000.0,
        "loan_amount": 40000.0,
        "loan_duration_months": 12,
        "employment_type": "Salaried",
        "existing_loans": 1,
        "previous_defaults": 0,
        "credit_score": 720,
        "recent_applications": 0,
        "repayment_history": "Good",
    }
    result = predict_fraud_risk(sample_app)

    assert "credit_risk_probability" in result
    assert "credit_risk_score" in result
    assert "anomaly_score" in result
    assert "composite_score" in result
    assert "model_hash" in result
    assert result["model_version"] == "fraud-model-v2"
    assert 0.0 <= result["credit_risk_probability"] <= 1.0
    assert 0.0 <= result["anomaly_score"] <= 100.0
    assert 0.0 <= result["composite_score"] <= 100.0
    assert result["risk_level"] in ["LOW", "MEDIUM", "HIGH"]


def test_04_anomaly_detector_sensitivity():
    """Validates that abnormal behavioral ratios trigger significantly higher anomaly scores."""
    normal_app = {
        "monthly_income": 40000.0,
        "loan_amount": 25000.0,
        "loan_duration_months": 12,
        "existing_loans": 0,
        "recent_applications": 0,
    }
    anomalous_app = {
        "monthly_income": 5000.0,
        "loan_amount": 180000.0,  # Extreme 36x loan-to-income mismatch
        "loan_duration_months": 6,
        "existing_loans": 5,      # High existing debt
        "recent_applications": 4, # High application burst
    }

    normal_score = predict_anomaly_score(normal_app)
    anomaly_score = predict_anomaly_score(anomalous_app)

    assert anomaly_score > normal_score
    assert anomaly_score >= 50.0  # Should be flagged as severe anomaly


def test_05_demographic_fairness_report():
    """Validates that the demographic fairness report satisfies fair lending criteria."""
    assert os.path.exists(FAIRNESS_REPORT_FILE), f"Missing fairness report: {FAIRNESS_REPORT_FILE}"
    with open(FAIRNESS_REPORT_FILE, "r", encoding="utf-8") as f:
        report = json.load(f)

    assert "age_fairness" in report
    assert "employment_fairness" in report
    # Disparate impact ratio should exceed the 0.80 four-fifths rule threshold
    assert report["age_fairness"]["disparate_impact_ratio"] >= 0.80
    assert report["employment_fairness"]["disparate_impact_ratio"] >= 0.80
    assert report["overall_adverse_impact_warning"] is False


def test_06_drift_monitoring_psi_calculation():
    """Validates that Population Stability Index (PSI) detects identity vs shifted distributions."""
    import numpy as np
    baseline = np.random.normal(500, 50, 1000)
    identical = np.random.normal(500, 50, 1000)
    drifted = np.random.normal(650, 80, 1000)

    psi_ident = calculate_psi(baseline, identical)
    psi_drift = calculate_psi(baseline, drifted)

    assert psi_ident < 0.10  # Stable / negligible drift
    assert psi_drift > 0.25  # Significant drift detected


def test_07_external_validation_report():
    """Validates that external validation was executed on held-out shifted distribution."""
    assert os.path.exists(EXTERNAL_VALIDATION_FILE), f"Missing external validation: {EXTERNAL_VALIDATION_FILE}"
    with open(EXTERNAL_VALIDATION_FILE, "r", encoding="utf-8") as f:
        report = json.load(f)

    assert "metrics" in report
    assert report["metrics"]["roc_auc"] > 0.70
    assert report["metrics"]["brier_score"] < 0.25


def test_08_prediction_database_persistence(db_session=None):
    """Validates that evaluate_and_record_fraud_prediction stores model_hash and anomaly scores."""
    session = SessionLocal()
    try:
        from app.services.fraud_service import evaluate_and_record_fraud_prediction

        # Retrieve or create test loan application
        test_loan = session.query(LoanApplication).first()
        if not test_loan:
            pytest.skip("No loan application in database to evaluate.")

        pred = evaluate_and_record_fraud_prediction(session, test_loan)
        session.commit()
        session.refresh(pred)

        assert pred.model_version == "fraud-model-v2"
        assert pred.model_hash is not None and len(pred.model_hash) == 64
        assert pred.credit_risk_score is not None
        assert pred.anomaly_score is not None
    finally:
        session.close()
