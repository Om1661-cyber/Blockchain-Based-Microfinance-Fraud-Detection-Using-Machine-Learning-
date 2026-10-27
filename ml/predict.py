import os
import sys
import json
from typing import Dict, Any, Union
import joblib
import pandas as pd

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.config import (
    MODEL_FILE,
    METADATA_FILE,
    RISK_THRESHOLD_LOW,
    RISK_THRESHOLD_HIGH,
    MODEL_VERSION,
    ALL_FEATURES,
)
from ml.preprocessing import validate_input_dataframe

# Global caches
_CACHED_MODEL = None
_CACHED_METADATA = None


def load_metadata(metadata_path: str = METADATA_FILE) -> Dict[str, Any]:
    """Loads and caches model metadata including cost-derived thresholds and hashes."""
    global _CACHED_METADATA
    if _CACHED_METADATA is None:
        if os.path.exists(metadata_path):
            try:
                with open(metadata_path, "r", encoding="utf-8") as f:
                    _CACHED_METADATA = json.load(f)
            except Exception:
                _CACHED_METADATA = {}
        else:
            _CACHED_METADATA = {}
    return _CACHED_METADATA


def get_model(model_path: str = MODEL_FILE):
    """
    Retrieves or lazily loads the serialized model pipeline.
    """
    global _CACHED_MODEL
    if _CACHED_MODEL is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model file not found at '{model_path}'. "
                f"Please run 'python -m ml.train' first to train and save the model."
            )
        _CACHED_MODEL = joblib.load(model_path)
    return _CACHED_MODEL


def classify_risk_score(
    risk_score: float,
    threshold_low: float = RISK_THRESHOLD_LOW,
    threshold_high: float = RISK_THRESHOLD_HIGH,
) -> str:
    """
    Maps continuous composite risk score (0-100) to qualitative risk category
    based on cost matrix-derived boundaries.
    """
    if risk_score < threshold_low:
        return "LOW"
    elif risk_score < threshold_high:
        return "MEDIUM"
    else:
        return "HIGH"


def predict_fraud_risk(
    application_data: Union[Dict[str, Any], pd.DataFrame],
    model_path: str = MODEL_FILE,
) -> Dict[str, Any]:
    """
    Evaluates loan application through the dual-stage risk pipeline:
      1. Calibrated credit / default risk probability (0.0 to 1.0)
      2. Unsupervised behavioral anomaly score (Isolation Forest, 0.0 to 100.0)
      3. Composite risk tier: 0.65 * credit_risk + 0.35 * anomaly_score

    Returns full risk breakdown with cryptographic model hash and governance version.
    """
    model = get_model(model_path)
    metadata = load_metadata()

    threshold_low = metadata.get("numeric_thresholds", {}).get("threshold_low", RISK_THRESHOLD_LOW)
    threshold_high = metadata.get("numeric_thresholds", {}).get("threshold_high", RISK_THRESHOLD_HIGH)
    model_hash = metadata.get("model_hash", "")
    version = metadata.get("model_version", MODEL_VERSION)

    # Standardize input to DataFrame
    if isinstance(application_data, dict):
        df_input = pd.DataFrame([application_data])
    elif isinstance(application_data, pd.DataFrame):
        df_input = application_data.copy()
    else:
        raise TypeError("Input must be a dictionary or pandas DataFrame.")

    # Validate feature presence
    validate_input_dataframe(df_input, expected_features=ALL_FEATURES)
    df_features = df_input[ALL_FEATURES]

    # Stage 1: Calibrated Credit / Default Risk
    probabilities = model.predict_proba(df_features)
    credit_risk_prob = float(probabilities[0, 1])
    credit_risk_score = round(credit_risk_prob * 100.0, 2)

    # Stage 2: Behavioral Anomaly Detection
    try:
        from ml.anomaly import predict_anomaly_score
        anomaly_score = predict_anomaly_score(df_input)
    except Exception:
        anomaly_score = 0.0

    # Stage 3: Composite Risk Score (65% Credit Risk, 35% Behavioral Anomaly)
    composite_score = round((0.65 * credit_risk_score) + (0.35 * anomaly_score), 2)
    risk_level = classify_risk_score(composite_score, threshold_low, threshold_high)

    return {
        "credit_risk_probability": round(credit_risk_prob, 4),
        "credit_risk_score": credit_risk_score,
        "anomaly_score": anomaly_score,
        "composite_score": composite_score,
        "fraud_probability": round(credit_risk_prob, 4),  # backwards compatibility alias
        "risk_score": composite_score,  # backwards compatibility alias
        "risk_level": risk_level,
        "model_version": version,
        "model_hash": model_hash,
        "threshold_low": threshold_low,
        "threshold_high": threshold_high,
    }


def run_sample_predictions():
    print("\n========================================================")
    print("        INFERENCE TEST ON DEMO LOAN APPLICATIONS       ")
    print("========================================================")

    demo_cases = [
        {
            "name": "Case 1: Low-Risk Borrower (Solid profile)",
            "data": {
                "age": 38,
                "monthly_income": 35000.0,
                "loan_amount": 45000.0,
                "loan_duration_months": 12,
                "employment_type": "Salaried",
                "existing_loans": 1,
                "previous_defaults": 0,
                "credit_score": 730,
                "recent_applications": 0,
                "repayment_history": "Excellent",
            },
        },
        {
            "name": "Case 2: Medium-Risk Borrower (Moderate debt burden & fair history)",
            "data": {
                "age": 32,
                "monthly_income": 20000.0,
                "loan_amount": 35000.0,
                "loan_duration_months": 12,
                "employment_type": "Self-Employed",
                "existing_loans": 1,
                "previous_defaults": 0,
                "credit_score": 610,
                "recent_applications": 1,
                "repayment_history": "Fair",
            },
        },
        {
            "name": "Case 3: High-Risk Application (Burst velocity, defaults & mismatch)",
            "data": {
                "age": 24,
                "monthly_income": 6000.0,
                "loan_amount": 75000.0,
                "loan_duration_months": 6,
                "employment_type": "Unemployed",
                "existing_loans": 4,
                "previous_defaults": 2,
                "credit_score": 480,
                "recent_applications": 3,
                "repayment_history": "Poor",
            },
        },
    ]

    for case in demo_cases:
        res = predict_fraud_risk(case["data"])
        print(f"\n{case['name']}:")
        print(f"  - Credit Risk Score : {res['credit_risk_score']:.2f}/100 (Prob: {res['credit_risk_probability']:.4f})")
        print(f"  - Anomaly Score     : {res['anomaly_score']:.2f}/100")
        print(f"  - Composite Score   : {res['composite_score']:.2f}/100")
        print(f"  - Final Risk Level  : {res['risk_level']}")
        print(f"  - Model Governance  : {res['model_version']} (Hash: {res['model_hash'][:12]}...)")


if __name__ == "__main__":
    run_sample_predictions()
