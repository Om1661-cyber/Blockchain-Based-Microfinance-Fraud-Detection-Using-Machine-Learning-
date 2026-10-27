"""
Fraud Risk Prediction REST Endpoints
====================================
Provides endpoints to fetch ML fraud predictions, trigger re-evaluation,
and retrieve individual transparent feature-level prediction explanations.
"""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_role
from app.database.database import get_db
from app.models.fraud_prediction import FraudPrediction
from app.models.loan import LoanApplication
from app.models.user import User, UserRole
from app.schemas.fraud import FraudPredictionResponse, FraudExplanationResponse
from app.services.fraud_service import (
    evaluate_and_record_fraud_prediction,
    explain_loan_prediction,
)

router = APIRouter()


@router.get(
    "/{loan_id}",
    response_model=FraudPredictionResponse,
    summary="Get fraud prediction details for a specific loan application",
)
def get_fraud_prediction(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves the machine learning fraud prediction for a loan application.
    Authorized for the loan owner or an administrator.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found",
        )

    # Authorization check
    if current_user.role != UserRole.ADMIN and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to view this loan's prediction",
        )

    prediction = (
        db.query(FraudPrediction)
        .filter(FraudPrediction.loan_application_id == loan_id)
        .first()
    )

    if not prediction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No fraud prediction record found for loan #{loan_id}",
        )

    return prediction


@router.get(
    "/{loan_id}/explain",
    response_model=FraudExplanationResponse,
    summary="Get transparent feature-level explanation for a loan prediction",
)
def get_prediction_explanation(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Computes exact, transparent feature contributions for the specified loan.
    Calculates positive risk drivers and negative risk mitigators using the
    trained Logistic Regression decision function.
    Authorized for the loan owner or administrators.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found",
        )

    # Authorization check
    if current_user.role != UserRole.ADMIN and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to view this loan's prediction explanation",
        )

    return explain_loan_prediction(loan)


@router.post(
    "/predict/{loan_id}",
    response_model=FraudPredictionResponse,
    summary="Trigger ML fraud evaluation for a loan application (Admin only)",
)
def predict_fraud(
    loan_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN)),
):
    """
    Evaluates loan application features using the trained ML model pipeline,
    creates/updates the FraudPrediction record, and returns the result.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found",
        )

    prediction = evaluate_and_record_fraud_prediction(db, loan)
    db.commit()
    db.refresh(prediction)
    return prediction
