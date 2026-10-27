"""Loan Application Pydantic Schemas"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models.loan import LoanStatus
from app.schemas.fraud import FraudPredictionResponse
from app.schemas.blockchain import BlockchainTransactionResponse

class LoanApplicationCreate(BaseModel):
    age: int = Field(..., ge=18, le=100)
    loan_amount: float = Field(..., gt=0)
    loan_duration_months: int = Field(..., ge=1, le=60)
    monthly_income: float = Field(..., gt=0)
    employment_type: str = Field(..., min_length=2)
    existing_loans: int = Field(default=0, ge=0)
    previous_defaults: int = Field(default=0, ge=0)
    credit_score: int = Field(..., ge=300, le=850)
    recent_applications: int = Field(default=0, ge=0)
    repayment_history: str = Field(..., min_length=2)

class LoanApplicationResponse(BaseModel):
    id: int
    user_id: int
    age: int
    loan_amount: float
    loan_duration_months: int
    monthly_income: float
    employment_type: str
    existing_loans: int
    previous_defaults: int
    credit_score: int
    recent_applications: int
    repayment_history: str
    status: LoanStatus
    created_at: datetime
    updated_at: datetime
    fraud_prediction: Optional[FraudPredictionResponse] = None
    blockchain_transaction: Optional[BlockchainTransactionResponse] = None

    model_config = ConfigDict(from_attributes=True)
