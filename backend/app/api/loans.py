"""
Loan Application REST Endpoints
===============================
Provides authenticated endpoints to submit loan applications, list applications,
and retrieve specific application details with integrated ML risk evaluation.
"""

from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.schemas.loan import LoanApplicationCreate, LoanApplicationResponse
from app.services import loan_service

router = APIRouter()


@router.post(
    "/",
    response_model=LoanApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a new microfinance loan application",
)
def create_loan(
    loan_in: LoanApplicationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Submits a new loan application for the authenticated borrower.
    Executes real Phase 3 ML fraud detection inference, creates the fraud prediction record,
    assigns the appropriate review status, and writes an audit log entry.
    """
    return loan_service.create_loan_application(
        db=db,
        user=current_user,
        loan_in=loan_in,
    )


@router.get(
    "/",
    response_model=List[LoanApplicationResponse],
    summary="List loan applications for current user (or all if admin)",
)
def list_loans(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves loan applications.
    Borrowers see only their own applications; Administrators see all applications.
    """
    return loan_service.get_loans(
        db=db,
        current_user=current_user,
    )


@router.get(
    "/{loan_id}",
    response_model=LoanApplicationResponse,
    summary="Get loan application details by ID",
)
def get_loan(
    loan_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Retrieves a single loan application by ID.
    Authorized for the loan owner or administrators.
    """
    return loan_service.get_loan_by_id(
        db=db,
        loan_id=loan_id,
        current_user=current_user,
    )
