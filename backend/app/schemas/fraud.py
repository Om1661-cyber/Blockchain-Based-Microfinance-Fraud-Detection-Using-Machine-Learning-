"""Fraud Prediction Pydantic Schemas"""

from datetime import datetime
from pydantic import BaseModel
from app.models.fraud_prediction import RiskLevel

class FraudPredictionResponse(BaseModel):
    id: int
    loan_application_id: int
    fraud_probability: float
    risk_score: float
    risk_level: RiskLevel
    model_version: str
    created_at: datetime

    class Config:
        from_attributes = True

class FraudEvaluationResult(BaseModel):
    fraud_probability: float
    risk_score: float
    risk_level: RiskLevel
