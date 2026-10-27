"""
Behavioral Anomaly Detection Engine (Isolation Forest)
======================================================
Trains and evaluates an unsupervised Isolation Forest on applicant behavioral
and financial capacity signals (loan-to-income ratio, application velocity,
debt load, loan duration).

Outputs an anomaly score scaled from 0.0 to 100.0, independent of credit default risk.
"""

import os
import sys
from typing import Dict, Any, Union
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import RobustScaler
from sklearn.pipeline import Pipeline

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from ml.config import (
    ANOMALY_MODEL_FILE,
    ANOMALY_FEATURES,
    RANDOM_STATE,
)

_CACHED_ANOMALY_MODEL = None


def extract_behavioral_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Constructs derived behavioral features from raw application data.
    """
    X = pd.DataFrame(index=df.index)
    monthly_inc = df["monthly_income"].clip(lower=100.0)
    loan_amt = df["loan_amount"]

    X["loan_to_income"] = loan_amt / monthly_inc
    X["loan_amount"] = loan_amt
    X["monthly_income"] = monthly_inc
    X["loan_duration_months"] = df["loan_duration_months"]
    X["existing_loans"] = df["existing_loans"]
    X["recent_applications"] = df["recent_applications"]

    return X


def train_anomaly_detector(df: pd.DataFrame) -> Pipeline:
    """
    Trains an Isolation Forest anomaly pipeline on behavioral features.
    """
    X = extract_behavioral_features(df)

    pipeline = Pipeline(
        steps=[
            ("scaler", RobustScaler()),
            (
                "isolation_forest",
                IsolationForest(
                    n_estimators=150,
                    max_samples="auto",
                    contamination=0.08,  # Expect ~8% severe behavioral anomalies
                    random_state=RANDOM_STATE,
                    n_jobs=-1,
                ),
            ),
        ]
    )

    pipeline.fit(X)
    os.makedirs(os.path.dirname(ANOMALY_MODEL_FILE), exist_ok=True)
    joblib.dump(pipeline, ANOMALY_MODEL_FILE)
    print(f"Anomaly detection model saved to: {ANOMALY_MODEL_FILE}")
    return pipeline


def get_anomaly_model(model_path: str = ANOMALY_MODEL_FILE) -> Pipeline:
    """Lazily loads and caches the anomaly detection pipeline."""
    global _CACHED_ANOMALY_MODEL
    if _CACHED_ANOMALY_MODEL is None:
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"Anomaly model not found at '{model_path}'. "
                "Please run training first."
            )
        _CACHED_ANOMALY_MODEL = joblib.load(model_path)
    return _CACHED_ANOMALY_MODEL


def predict_anomaly_score(
    application_data: Union[Dict[str, Any], pd.DataFrame],
    model_path: str = ANOMALY_MODEL_FILE,
) -> float:
    """
    Calculates behavioral anomaly score in range [0.0, 100.0].
    Higher scores indicate higher deviation from normal borrowing behavior.
    """
    model = get_anomaly_model(model_path)

    if isinstance(application_data, dict):
        df_input = pd.DataFrame([application_data])
    else:
        df_input = application_data.copy()

    X = extract_behavioral_features(df_input)

    iso_forest = model.named_steps["isolation_forest"]
    scaler = model.named_steps["scaler"]

    X_scaled = scaler.transform(X)
    raw_scores = iso_forest.decision_function(X_scaled)
    raw_score = float(raw_scores[0])

    # Map raw score [-0.25, 0.20] to [100.0, 0.0] monotonically
    normalized = 1.0 - (raw_score - (-0.25)) / (0.20 - (-0.25))
    clipped = float(np.clip(normalized, 0.0, 1.0))
    anomaly_score = round(clipped * 100.0, 2)

    return anomaly_score
