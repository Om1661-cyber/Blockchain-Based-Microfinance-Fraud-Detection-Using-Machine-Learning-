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


from app.services.kyc_service import kyc_service
from app.services.history_service import history_service
from app.services.fraud_rules import fraud_rules_engine


def create_loan_application(
    db: Session,
    user: User,
    loan_in: LoanApplicationCreate,
) -> LoanApplication:
    """
    Creates a new microfinance loan application in PostgreSQL.
    Strictly verifies borrower KYC, derives risk history server-side from internal records,
    evaluates rule-based signals, executes ML inference, and writes an audit log entry.
    All operations are committed in a single atomic database transaction.
    """
    try:
        # 1. Enforce KYC Verification Requirement
        profile = kyc_service.get_profile_by_user_id(db, user.id)
        kyc_status_str = getattr(profile.kyc_status, "value", str(profile.kyc_status)) if profile else "NONE"
        if not profile or kyc_status_str != "VERIFIED":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="KYC verification is required before submitting a loan application.",
            )

        # 2. Derive authoritative credit and inquiry history server-side
        history = history_service.derive_borrower_history(db, user.id)

        # 3. Initialize LoanApplication entity
        loan = LoanApplication(
            user_id=user.id,
            age=loan_in.age,
            loan_amount=loan_in.loan_amount,
            loan_duration_months=loan_in.loan_duration_months,
            purpose=loan_in.purpose.strip() if loan_in.purpose else "Business Expansion",
            monthly_income=loan_in.monthly_income,
            employment_type=loan_in.employment_type.strip(),
            existing_loans=history["existing_loans"],
            previous_defaults=history["previous_defaults"],
            credit_score=history["credit_score"],
            recent_applications=history["recent_applications"],
            repayment_history=history["repayment_history"],
            group_id=loan_in.group_id,
            status=LoanStatus.PENDING,
        )
        db.add(loan)
        db.flush()  # Flush to generate loan.id for foreign key reference

        # 4. Evaluate rule-based fraud signals
        rule_flags = fraud_rules_engine.evaluate_rules(
            db=db,
            user_id=user.id,
            loan_amount=loan.loan_amount,
            monthly_income=loan.monthly_income,
            profile=profile,
        )
        has_high_rule = fraud_rules_engine.has_high_severity(rule_flags)

        # 5. Execute ML model fraud prediction and record prediction with rule flags
        prediction = evaluate_and_record_fraud_prediction(
            db=db,
            loan=loan,
            rule_flags=rule_flags,
            flagged_for_manual_review=has_high_rule,
        )

        # 6. Update loan status based on ML risk classification and rule triggers
        risk_str = prediction.risk_level.value if hasattr(prediction.risk_level, "value") else str(prediction.risk_level)
        if risk_str == "HIGH" or has_high_rule:
            loan.status = LoanStatus.FRAUD_REVIEW if risk_str == "HIGH" else LoanStatus.MANUAL_REVIEW
        elif risk_str == "MEDIUM":
            loan.status = LoanStatus.MANUAL_REVIEW
        elif risk_str == "LOW":
            loan.status = LoanStatus.APPROVED_FOR_PROCESSING

        # 7. Write audit log entry
        audit_entry = AuditLog(
            user_id=user.id,
            loan_application_id=loan.id,
            action="LOAN_SUBMITTED",
            description=(
                f"Loan #{loan.id} submitted for ₹{loan.loan_amount:,.2f} "
                f"by {user.email}. ML Risk Tier: {risk_str} (Score: {prediction.risk_score:.1f}, Prob: {prediction.fraud_probability:.4f}). "
                f"Rule Flags Triggered: {len(rule_flags)}"
            ),
        )
        db.add(audit_entry)

        # 8. Commit all changes atomically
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


def apply_admin_decision(
    db: Session,
    loan_id: int,
    admin_user: User,
    decision_str: str,
    notes: Optional[str] = None,
) -> LoanApplication:
    """
    Enforces administrator loan decision workflow:
    - Validates allowed decisions: APPROVED, REJECTED, MANUAL_REVIEW.
    - Prevents arbitrary updates on non-existent loans (HTTP 404).
    - Enforces status transition rules (rejects modifying finalized terminal loans).
    - Updates loan status transactionally.
    - Records an audit log event with administrator identity and review remarks.
    - Preserves borrower ownership and financial features.
    """
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found",
        )

    norm_decision = decision_str.strip().upper()
    allowed_decisions = {
        "APPROVED": LoanStatus.APPROVED,
        "REJECTED": LoanStatus.REJECTED,
        "MANUAL_REVIEW": LoanStatus.MANUAL_REVIEW,
    }

    if norm_decision not in allowed_decisions:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid decision '{decision_str}'. Supported decisions are: APPROVED, REJECTED, MANUAL_REVIEW",
        )

    target_status = allowed_decisions[norm_decision]

    # Enforce status transitions: finalized terminal decisions cannot be modified
    if loan.status in (LoanStatus.APPROVED, LoanStatus.REJECTED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot change decision for loan #{loan_id}: application is already finalized as {loan.status.value}",
        )

    if loan.status == target_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Loan application #{loan_id} is already in {target_status.value} status",
        )

    previous_status = loan.status
    loan.status = target_status

    # Record transactional audit log
    remarks_text = f" Notes: {notes.strip()}" if notes and notes.strip() else ""
    audit_entry = AuditLog(
        user_id=admin_user.id,
        loan_application_id=loan.id,
        action=f"ADMIN_{norm_decision}",
        description=(
            f"Admin {admin_user.name} ({admin_user.email}) changed status of loan #{loan.id} "
            f"from {previous_status.value} to {target_status.value}.{remarks_text}"
        ),
    )
    db.add(audit_entry)
    db.commit()
    db.refresh(loan)

    return loan

