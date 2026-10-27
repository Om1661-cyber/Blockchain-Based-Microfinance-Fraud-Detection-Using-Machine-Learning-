"""Fraud Prediction & Explainability Pydantic Schemas"""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict
from app.models.fraud_prediction import RiskLevel


class FraudPredictionResponse(BaseModel):
    id: int
    loan_application_id: int
    fraud_probability: float
    risk_score: float
    risk_level: RiskLevel
    credit_risk_score: Optional[float] = None
    anomaly_score: Optional[float] = None
    model_version: str
    model_hash: Optional[str] = None
    rule_flags: Optional[List[Dict[str, Any]]] = None
    flagged_for_manual_review: bool = False
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FraudEvaluationResult(BaseModel):
    fraud_probability: float
    risk_score: float
    risk_level: RiskLevel


class FeatureContribution(BaseModel):
    """
    Individual feature contribution on the model log-odds decision boundary.
    Formula: contribution = coefficient * transformed_value
    """
    feature_name: str
    display_name: str
    raw_value: Any
    transformed_value: float
    coefficient: float
    contribution: float
    impact_direction: str  # "INCREASES_RISK" | "DECREASES_RISK"


class FraudExplanationResponse(BaseModel):
    """
    Transparent mathematical explanation of individual loan fraud risk score.
    Preserves exact trained model pipeline and feature contributions.
    """
    loan_id: int
    fraud_probability: float
    risk_score: float
    risk_level: RiskLevel
    model_version: str
    intercept: float
    log_odds: float
    contributions: List[FeatureContribution]
    top_risk_drivers: List[FeatureContribution]
    top_risk_mitigators: List[FeatureContribution]
    methodology: str
    limitations_notice: str
