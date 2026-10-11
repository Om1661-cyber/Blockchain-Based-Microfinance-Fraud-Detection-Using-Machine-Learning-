"""
Loan Application Business Logic Service
========================================
Manages loan creation, retrieval, authorization checks, and automated ML fraud evaluation.
"""

from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.loan import LoanApplication, LoanStatus
from app.models.user import User, UserRole
from app.schemas.loan import LoanApplicationCreate
from app.services.fraud_service import evaluate_and_record_fraud_prediction


def create_loan_application(
    db: Session,
    user: User,
    loan_in: LoanApplicationCreate,
) -> LoanApplication:
    """
    Creates a new microfinance loan application in PostgreSQL, executes
    real Phase 3 machine learning fraud risk inference, links the fraud prediction,
    assigns the appropriate initial review status, and writes an audit log entry.
    
    All operations are committed in a single atomic database transaction.
    """
    try:
        # 1. Initialize LoanApplication entity
        loan = LoanApplication(
            user_id=user.id,
            age=loan_in.age,
            loan_amount=loan_in.loan_amount,
            loan_duration_months=loan_in.loan_duration_months,
            monthly_income=loan_in.monthly_income,
            employment_type=loan_in.employment_type.strip(),
            existing_loans=loan_in.existing_loans,
            previous_defaults=loan_in.previous_defaults,
            credit_score=loan_in.credit_score,
            recent_applications=loan_in.recent_applications,
            repayment_history=loan_in.repayment_history.strip(),
            status=LoanStatus.PENDING,
        )
        db.add(loan)
        db.flush()  # Flush to generate loan.id for foreign key reference

        # 2. Execute ML model fraud prediction and link to loan
        prediction = evaluate_and_record_fraud_prediction(db, loan)

        # 3. Update loan status based on ML risk classification
        risk_str = prediction.risk_level.value if hasattr(prediction.risk_level, "value") else str(prediction.risk_level)
        if risk_str == "HIGH":
            loan.status = LoanStatus.FRAUD_REVIEW
        elif risk_str == "MEDIUM":
            loan.status = LoanStatus.MANUAL_REVIEW
        elif risk_str == "LOW":
            loan.status = LoanStatus.APPROVED_FOR_PROCESSING

        # 4. Write audit log entry
        audit_entry = AuditLog(
            user_id=user.id,
            loan_application_id=loan.id,
            action="LOAN_SUBMITTED",
            description=(
                f"Loan #{loan.id} submitted for ₹{loan.loan_amount:,.2f} "
                f"by {user.email}. ML Risk Tier: {risk_str} (Score: {prediction.risk_score:.1f}, Prob: {prediction.fraud_probability:.4f})"
            ),
        )
        db.add(audit_entry)

        # 5. Commit all changes atomically
        db.commit()
        db.refresh(loan)
        return loan

    except Exception as e:
        db.rollback()
        raise e


def get_loan_by_id(
    db: Session,
    loan_id: int,
    current_user: User,
) -> LoanApplication:
    """
    Retrieves a loan application by ID.
    Enforces authorization: Borrowers can only view their own applications; Admins can view any.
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
            detail="Access denied: You do not have permission to view this loan application",
        )

    return loan


def get_loans(
    db: Session,
    current_user: User,
) -> List[LoanApplication]:
    """
    Retrieves a list of loan applications.
    Borrowers receive only their submitted applications.
    Administrators receive all applications across the platform.
    """
    query = db.query(LoanApplication)
    if current_user.role != UserRole.ADMIN:
        query = query.filter(LoanApplication.user_id == current_user.id)

    return query.order_by(LoanApplication.id.desc()).all()
