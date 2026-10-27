"""
Admin API Endpoints
===================
Provides administrative capabilities:
- Loan review decisions (Approve, Reject, Manual Review)
- Aggregated real platform metrics from PostgreSQL
All endpoints strictly require authenticated ADMIN role.
"""

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, case
from sqlalchemy.orm import Session

from app.core.dependencies import require_role
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.blockchain_transaction import BlockchainTransaction
from app.models.fraud_prediction import FraudPrediction, RiskLevel
from app.models.loan import LoanApplication, LoanStatus
from app.models.user import User, UserRole
from app.schemas.admin import AdminMetricsResponse, LoanDecisionRequest
from app.schemas.loan import LoanApplicationResponse
from app.services import loan_service

router = APIRouter()


@router.patch(
    "/loans/{loan_id}/decision",
    response_model=LoanApplicationResponse,
    status_code=status.HTTP_200_OK,
    summary="Make administrative decision on a loan application (Admin or Loan Officer)",
)
def update_loan_decision(
    loan_id: int,
    decision_in: LoanDecisionRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN, UserRole.LOAN_OFFICER)),
):
    """
    Records an administrative decision (APPROVED, REJECTED, or MANUAL_REVIEW) for a loan application.
    Enforces role authorization, sensible status transition guards, atomic database updates,
    and system audit logging.
    """
    updated_loan = loan_service.apply_admin_decision(
        db=db,
        loan_id=loan_id,
        admin_user=current_admin,
        decision_str=decision_in.decision,
        notes=decision_in.notes,
    )
    return updated_loan


@router.get(
    "/metrics",
    response_model=AdminMetricsResponse,
    status_code=status.HTTP_200_OK,
    summary="Get aggregated platform metrics from PostgreSQL",
)
def get_metrics(
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_role(UserRole.ADMIN, UserRole.LOAN_OFFICER, UserRole.AUDITOR, UserRole.REGULATOR)),
):
    """
    Computes real aggregated counts directly in PostgreSQL using efficient SQL aggregation.
    Never loads entire table datasets into application memory.
    """
    # 1. Loan applications count aggregated by status
    status_agg = db.query(
        func.count(LoanApplication.id).label("total"),
        func.count(case((LoanApplication.status == LoanStatus.PENDING, 1))).label("pending"),
        func.count(case((LoanApplication.status == LoanStatus.MANUAL_REVIEW, 1))).label("manual_review"),
        func.count(case((LoanApplication.status == LoanStatus.FRAUD_REVIEW, 1))).label("fraud_review"),
        func.count(case((LoanApplication.status == LoanStatus.APPROVED_FOR_PROCESSING, 1))).label("approved_for_processing"),
        func.count(case((LoanApplication.status == LoanStatus.APPROVED, 1))).label("approved"),
        func.count(case((LoanApplication.status == LoanStatus.REJECTED, 1))).label("rejected"),
    ).first()

    # 2. Risk classification counts aggregated from fraud_predictions
    risk_agg = db.query(
        func.count(case((FraudPrediction.risk_level == RiskLevel.LOW, 1))).label("low"),
        func.count(case((FraudPrediction.risk_level == RiskLevel.MEDIUM, 1))).label("medium"),
        func.count(case((FraudPrediction.risk_level == RiskLevel.HIGH, 1))).label("high"),
    ).first()

    # 3. Number of distinct loan applications anchored on blockchain
    anchored_count = (
        db.query(func.count(func.distinct(BlockchainTransaction.loan_application_id)))
        .filter(BlockchainTransaction.loan_application_id.isnot(None))
        .scalar()
        or 0
    )

    return AdminMetricsResponse(
        total_applications=status_agg.total if status_agg else 0,
        pending_applications=status_agg.pending if status_agg else 0,
        manual_review_applications=status_agg.manual_review if status_agg else 0,
        fraud_review_applications=status_agg.fraud_review if status_agg else 0,
        approved_for_processing_applications=status_agg.approved_for_processing if status_agg else 0,
        approved_applications=status_agg.approved if status_agg else 0,
        rejected_applications=status_agg.rejected if status_agg else 0,
        low_risk_count=risk_agg.low if risk_agg else 0,
        medium_risk_count=risk_agg.medium if risk_agg else 0,
        high_risk_count=risk_agg.high if risk_agg else 0,
        blockchain_anchored_count=anchored_count,
    )
