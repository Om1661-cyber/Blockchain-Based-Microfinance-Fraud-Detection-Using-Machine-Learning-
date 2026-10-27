import os
import sys

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from typing import Dict, Any, Union
import joblib
import pandas as pd

from ml.config import (
    MODEL_FILE,
    RISK_THRESHOLD_LOW,
    RISK_THRESHOLD_HIGH,
    MODEL_VERSION,
    ALL_FEATURES,
)
from ml.preprocessing import validate_input_dataframe


# Global cache for the loaded model pipeline
_CACHED_MODEL = None


def get_model(model_path: str = MODEL_FILE):
    """
    Retrieves or lazily loads the serialized model pipeline.
    """
    global _CACHED_MODEL
    if _CACHED_MODEL is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Model file not found at '{model_path}'. "
                f"Please run 'python ml/train.py' first to train and save the model."
            )
        _CACHED_MODEL = joblib.load(model_path)
    return _CACHED_MODEL


def classify_risk_score(risk_score: float) -> str:
    """
    Maps continuous risk score (0-100) to qualitative risk category.
    Academic / prototype thresholds:
      - LOW:    score < 30
      - MEDIUM: 30 <= score < 70
      - HIGH:   score >= 70
    """
    if risk_score < RISK_THRESHOLD_LOW:
        return "LOW"
    elif risk_score < RISK_THRESHOLD_HIGH:
        return "MEDIUM"
    else:
        return "HIGH"


def predict_fraud_risk(
    application_data: Union[Dict[str, Any], pd.DataFrame],
    model_path: str = MODEL_FILE,
) -> Dict[str, Any]:
    """
    Takes loan application feature dictionary or DataFrame row and returns:
    {
        "fraud_probability": float (0.0000 to 1.0000),
        "risk_score": float (0.00 to 100.00),
        "risk_level": "LOW" | "MEDIUM" | "HIGH",
        "model_version": str
    }
    """
    model = get_model(model_path)

    # Standardize input to single-row DataFrame
    if isinstance(application_data, dict):
        df_input = pd.DataFrame([application_data])
    elif isinstance(application_data, pd.DataFrame):
        df_input = application_data.copy()
    else:
        raise TypeError("Input must be a dictionary or pandas DataFrame.")

    # Validate feature presence
    validate_input_dataframe(df_input, expected_features=ALL_FEATURES)

    # Select and order required features
    df_features = df_input[ALL_FEATURES]

    # Model inference
    probabilities = model.predict_proba(df_features)
    fraud_prob = float(probabilities[0, 1])
    risk_score = round(fraud_prob * 100.0, 2)
    risk_level = classify_risk_score(risk_score)

    return {
        "fraud_probability": round(fraud_prob, 4),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "model_version": MODEL_VERSION,
    }


def run_sample_predictions():
    """
    Evaluates 3 distinct demonstration test cases through the real model pipeline:
    1. Low-risk application (stable employment, strong credit, no defaults)
    2. Medium-risk application (moderate debt, fair history, minor inquiries)
    3. High-risk application (multiple defaults, critical history, loan mismatch, velocity spikes)
    """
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
                "previous_defaults": 3,
                "credit_score": 380,
                "recent_applications": 6,
                "repayment_history": "Critical",
            },
        },
    ]

    for case in demo_cases:
        print(f"\n--- {case['name']} ---")
        print("Input Application:")
        for k, v in case["data"].items():
            print(f"  {k:<22}: {v}")

        result = predict_fraud_risk(case["data"])
        print("\nModel Output:")
        print(f"  Fraud Probability     : {result['fraud_probability']:.4f}")
        print(f"  Risk Score (0-100)    : {result['risk_score']}")
        print(f"  Risk Classification   : {result['risk_level']}")
        print(f"  Model Version         : {result['model_version']}")

    print("\n========================================================\n")


if __name__ == "__main__":
    run_sample_predictions()
