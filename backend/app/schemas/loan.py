"""Loan Application Pydantic Schemas"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models.loan import LoanStatus
from app.schemas.fraud import FraudPredictionResponse
from app.schemas.blockchain import BlockchainTransactionResponse


class LoanApplicationCreate(BaseModel):
    """
    Borrower submission schema.
    Borrowers only enter basic loan and demographic information:
    amount, tenure, purpose, monthly income, employment type, and age.
    Authoritative risk history (credit score, defaults, active loans, inquiries, repayment history)
    is strictly computed server-side by history_service and cannot be self-reported.
    """
    age: int = Field(..., ge=18, le=100, description="Borrower age (18-100)")
    loan_amount: float = Field(..., gt=0, description="Requested principal amount in INR")
    loan_duration_months: int = Field(..., ge=1, le=60, description="Repayment duration in months (1-60)")
    purpose: str = Field(default="Business Expansion", min_length=2, max_length=100, description="Purpose of loan")
    monthly_income: float = Field(..., gt=0, description="Declared monthly income in INR")
    employment_type: str = Field(..., min_length=2, max_length=50, description="Employment category")
    group_id: Optional[int] = Field(default=None, description="Optional peer-guarantee lending group ID")


class LoanApplicationResponse(BaseModel):
    id: int
    user_id: int
    age: int
    loan_amount: float
    loan_duration_months: int
    purpose: str
    monthly_income: float
    employment_type: str
    existing_loans: int
    previous_defaults: int
    credit_score: int
    recent_applications: int
    repayment_history: str
    group_id: Optional[int] = None
    status: LoanStatus
    created_at: datetime
    updated_at: datetime
    fraud_prediction: Optional[FraudPredictionResponse] = None
    blockchain_transaction: Optional[BlockchainTransactionResponse] = None

    model_config = ConfigDict(from_attributes=True)
