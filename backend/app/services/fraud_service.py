"""
Fraud Inference & Risk Classification Service
Evaluates loan application features using pre-trained ML model pipeline.
"""

import os
import sys
from typing import Dict, Any
from sqlalchemy.orm import Session

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.core.config import settings
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.loan import LoanApplication
from app.schemas.fraud import FraudEvaluationResult
from ml.predict import predict_fraud_risk


def calculate_risk_level(risk_score: float) -> RiskLevel:
    """Classifies risk score into standardized RiskLevel enum."""
    if risk_score < settings.RISK_THRESHOLD_LOW:
        return RiskLevel.LOW
    elif risk_score < settings.RISK_THRESHOLD_HIGH:
        return RiskLevel.MEDIUM
    else:
        return RiskLevel.HIGH


def evaluate_loan_fraud_risk(application_dict: dict) -> FraudEvaluationResult:
    """
    Evaluates loan application features using the trained ML model pipeline.
    """
    pred_res = predict_fraud_risk(application_dict)
    level_str = pred_res["risk_level"].upper()
    level = RiskLevel[level_str] if level_str in RiskLevel.__members__ else calculate_risk_level(pred_res["risk_score"])

    return FraudEvaluationResult(
        fraud_probability=pred_res["fraud_probability"],
        risk_score=int(round(pred_res["risk_score"])),
        risk_level=level,
    )


def evaluate_and_record_fraud_prediction(
    db: Session,
    loan: LoanApplication,
) -> FraudPrediction:
    """
    Extracts loan features, runs real ML inference via predict_fraud_risk(),
    creates or updates the FraudPrediction database record, and persists it.
    """
    features: Dict[str, Any] = {
        "age": loan.age,
        "monthly_income": float(loan.monthly_income),
        "loan_amount": float(loan.loan_amount),
        "loan_duration_months": int(loan.loan_duration_months),
        "employment_type": loan.employment_type,
        "existing_loans": int(loan.existing_loans),
        "previous_defaults": int(loan.previous_defaults),
        "credit_score": int(loan.credit_score),
        "recent_applications": int(loan.recent_applications),
        "repayment_history": loan.repayment_history,
    }

    ml_output = predict_fraud_risk(features)
    level_str = ml_output["risk_level"].upper()
    risk_level_enum = RiskLevel[level_str] if level_str in RiskLevel.__members__ else calculate_risk_level(ml_output["risk_score"])

    # Check if a prediction already exists for this loan application (1:1 relationship)
    prediction = (
        db.query(FraudPrediction)
        .filter(FraudPrediction.loan_application_id == loan.id)
        .first()
    )

    if prediction:
        prediction.fraud_probability = ml_output["fraud_probability"]
        prediction.risk_score = ml_output["risk_score"]
        prediction.risk_level = risk_level_enum
        prediction.model_version = ml_output["model_version"]
    else:
        prediction = FraudPrediction(
            loan_application_id=loan.id,
            fraud_probability=ml_output["fraud_probability"],
            risk_score=ml_output["risk_score"],
            risk_level=risk_level_enum,
            model_version=ml_output["model_version"],
        )
        db.add(prediction)

    return prediction
