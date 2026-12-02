"""
Loan Application Business Logic Service
========================================
Manages loan creation, retrieval, authorization checks, automated ML fraud evaluation,
automated blockchain outbox anchoring, and full lifecycle state machine transitions.
"""

import json
from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import generate_canonical_application_hash
from app.models.audit_log import AuditLog
from app.models.loan import LoanApplication, LoanStatus
from app.models.user import User, UserRole
from app.models.blockchain_outbox import BlockchainOutbox, OutboxStatus
from app.models.blockchain_transaction import BlockchainTransaction
from app.schemas.loan import LoanApplicationCreate
from app.services.fraud_service import evaluate_and_record_fraud_prediction
from app.services.kyc_service import kyc_service
from app.services.history_service import history_service
from app.services.fraud_rules import fraud_rules_engine
from app.services.blockchain_service import blockchain_service
from app.services.blockchain_worker import blockchain_worker


def create_loan_application(
    db: Session,
    user: User,
    loan_in: LoanApplicationCreate,
) -> LoanApplication:
    """
    Creates a new microfinance loan application in PostgreSQL.
    Strictly verifies borrower KYC, derives risk history server-side from internal records,
    evaluates rule-based signals, executes ML inference, writes an audit log entry,
    and queues an automated on-chain anchoring outbox task.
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
            hash_version=2,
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

        # 8. Queue automated on-chain anchoring outbox task only if not rejected or fraud review
        if loan.status not in (LoanStatus.REJECTED, LoanStatus.FRAUD_REVIEW):
            app_hash = generate_canonical_application_hash(loan, prediction, hash_version=2)
            risk_level_code = 0 if risk_str == "LOW" else (1 if risk_str == "MEDIUM" else 2)
            outbox_payload = {
                "application_hash": app_hash,
                "risk_level": risk_level_code,
                "model_hash": prediction.model_hash or ("0x" + "00" * 32),
                "identity_hmac": profile.national_id_hmac if profile else ("0x" + "00" * 32),
                "borrower_signature": loan.borrower_consent_signature,
            }
            outbox_entry = BlockchainOutbox(
                loan_id=loan.id,
                action="RECORD_SCORED_LOAN",
                payload=json.dumps(outbox_payload),
                status=OutboxStatus.PENDING,
            )
            db.add(outbox_entry)

        # 9. Commit all changes atomically
        db.commit()
        db.refresh(loan)

        # 10. Trigger immediate outbox worker attempt
        try:
            blockchain_worker.process_pending_outbox(db, limit=5)
        except Exception:
            pass

        return loan

    except Exception as e:
        db.rollback()
        raise e


def get_loan_by_id(
    db: Session,
    loan_id: int,
    current_user: User,
) -> LoanApplication:
    """Retrieves a loan application by ID enforcing role-based permissions."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Loan application #{loan_id} not found",
        )

    # Authorization check
    allowed_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_roles and loan.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: You do not have permission to view this loan application",
        )

    return loan


def get_loans(
    db: Session,
    current_user: User,
) -> List[LoanApplication]:
    """Retrieves list of loan applications with role scoping."""
    query = db.query(LoanApplication)
    allowed_management_roles = [UserRole.ADMIN, getattr(UserRole, "LOAN_OFFICER", "ADMIN"), getattr(UserRole, "AUDITOR", "ADMIN"), getattr(UserRole, "REGULATOR", "ADMIN")]
    if current_user.role not in allowed_management_roles:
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
    - Identity registry hook: verifies borrower cross-institution status on blockchain before approval.
    - Enforces status transition rules.
    - Transactionally queues blockchain outbox event for lifecycle update.
    - Emits audit log entry.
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

    # Terminal state checks
    if loan.status in (LoanStatus.APPROVED, LoanStatus.REJECTED, LoanStatus.DEFAULTED, LoanStatus.CLOSED):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot change decision for loan #{loan_id}: application is already finalized as {loan.status.value}",
        )

    if loan.status == target_status:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Loan application #{loan_id} is already in {target_status.value} status",
        )

    # --- REQUIREMENT: SEPARATION OF DUTIES & IDENTITY REGISTRY HOOK ---
    if target_status == LoanStatus.APPROVED:
        profile = kyc_service.get_profile_by_user_id(db, loan.user_id)
        if profile and profile.kyc_verified_by and profile.kyc_verified_by == admin_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Separation of duties violation: The officer who verified this borrower's KYC cannot approve their loan application.",
            )
        if profile and profile.national_id_hmac:
            stats = blockchain_service.check_borrower(profile.national_id_hmac)
            if stats.get("is_blacklisted"):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot approve loan: Borrower identity is blacklisted in cross-institution registry.",
                )
            if stats.get("active_loans", 0) >= 3 and not (notes and "override" in notes.lower()):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Cannot approve loan: Borrower has {stats['active_loans']} active loans across "
                        "institutions (limit 2). Explicit override required in review notes."
                    ),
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

    # Queue automated on-chain anchoring outbox task ONLY IF NOT REJECTED
    if target_status == LoanStatus.APPROVED:
        # Check if already anchored on chain
        is_anchored = blockchain_service.is_loan_anchored(db, loan.id)
        if not is_anchored:
            app_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)
            risk_level_code = 0
            if loan.fraud_prediction and loan.fraud_prediction.risk_level:
                lvl_str = str(loan.fraud_prediction.risk_level.value if hasattr(loan.fraud_prediction.risk_level, "value") else loan.fraud_prediction.risk_level).upper()
                risk_level_code = 0 if lvl_str == "LOW" else (1 if lvl_str == "MEDIUM" else 2)

            profile = kyc_service.get_profile_by_user_id(db, loan.user_id)
            outbox_payload = {
                "application_hash": app_hash,
                "risk_level": risk_level_code,
                "model_hash": getattr(loan.fraud_prediction, "model_hash", None) or ("0x" + "00" * 32),
                "identity_hmac": profile.national_id_hmac if profile else ("0x" + "00" * 32),
                "borrower_signature": loan.borrower_consent_signature,
            }
            db.add(BlockchainOutbox(
                loan_id=loan.id,
                action="RECORD_SCORED_LOAN",
                payload=json.dumps(outbox_payload),
                status=OutboxStatus.PENDING,
            ))

        new_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)
        outbox_entry = BlockchainOutbox(
            loan_id=loan.id,
            action="UPDATE_STATUS",
            payload=json.dumps({
                "status": target_status.value,
                "application_hash": new_hash,
            }),
            status=OutboxStatus.PENDING,
        )
        db.add(outbox_entry)
    elif target_status == LoanStatus.REJECTED:
        # When a loan application is REJECTED, strictly exclude it from the blockchain.
        # Cancel and delete any pending or unconfirmed outbox entries:
        db.query(BlockchainOutbox).filter(
            BlockchainOutbox.loan_id == loan.id,
            BlockchainOutbox.status.in_([OutboxStatus.PENDING, OutboxStatus.FAILED])
        ).delete(synchronize_session=False)

        # Remove any recorded blockchain transaction records for this rejected loan:
        db.query(BlockchainTransaction).filter(
            BlockchainTransaction.loan_application_id == loan.id
        ).delete(synchronize_session=False)
    elif target_status == LoanStatus.MANUAL_REVIEW:
        # Status changed to manual review; no blockchain update needed
        pass

    db.commit()
    db.refresh(loan)

    try:
        blockchain_worker.process_pending_outbox(db, limit=5)
    except Exception:
        pass

    return loan


# --- EXTENDED LIFECYCLE STATE TRANSITIONS ---

def disburse_loan(
    db: Session,
    loan_id: int,
    officer_user: User,
    notes: Optional[str] = None,
) -> LoanApplication:
    """Transitions loan from APPROVED to DISBURSED."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if loan.status != LoanStatus.APPROVED:
        raise HTTPException(status_code=400, detail=f"Cannot disburse loan in status {loan.status.value}. Must be APPROVED.")

    loan.status = LoanStatus.DISBURSED
    new_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)

    db.add(AuditLog(
        user_id=officer_user.id,
        loan_application_id=loan.id,
        action="LOAN_DISBURSED",
        description=f"Loan #{loan.id} disbursed. {notes or ''}".strip(),
    ))
    db.add(BlockchainOutbox(
        loan_id=loan.id,
        action="UPDATE_STATUS",
        payload=json.dumps({"status": "DISBURSED", "application_hash": new_hash}),
        status=OutboxStatus.PENDING,
    ))
    db.commit()
    db.refresh(loan)

    try:
        blockchain_worker.process_pending_outbox(db, limit=5)
    except Exception:
        pass
    return loan


def record_repayment(
    db: Session,
    loan_id: int,
    current_user: User,
    amount: float,
    is_final_payment: bool = False,
) -> LoanApplication:
    """Records a repayment, transitioning status to REPAYING or CLOSED."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if loan.status not in (LoanStatus.DISBURSED, LoanStatus.REPAYING):
        raise HTTPException(status_code=400, detail=f"Cannot record repayment for loan in status {loan.status.value}.")

    loan.status = LoanStatus.CLOSED if is_final_payment else LoanStatus.REPAYING
    new_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)

    db.add(AuditLog(
        user_id=current_user.id,
        loan_application_id=loan.id,
        action="LOAN_REPAID" if is_final_payment else "LOAN_REPAYMENT_INSTALLMENT",
        description=f"Repayment of ₹{amount:,.2f} recorded for Loan #{loan.id}. Status: {loan.status.value}",
    ))
    db.add(BlockchainOutbox(
        loan_id=loan.id,
        action="UPDATE_STATUS",
        payload=json.dumps({"status": loan.status.value, "application_hash": new_hash}),
        status=OutboxStatus.PENDING,
    ))
    db.commit()
    db.refresh(loan)

    try:
        blockchain_worker.process_pending_outbox(db, limit=5)
    except Exception:
        pass
    return loan


def record_default(
    db: Session,
    loan_id: int,
    admin_user: User,
    notes: Optional[str] = None,
) -> LoanApplication:
    """Transitions loan from DISBURSED/REPAYING to DEFAULTED."""
    loan = db.query(LoanApplication).filter(LoanApplication.id == loan_id).first()
    if not loan:
        raise HTTPException(status_code=404, detail="Loan not found.")
    if loan.status not in (LoanStatus.DISBURSED, LoanStatus.REPAYING):
        raise HTTPException(status_code=400, detail=f"Cannot default loan in status {loan.status.value}.")

    loan.status = LoanStatus.DEFAULTED
    new_hash = generate_canonical_application_hash(loan, loan.fraud_prediction, hash_version=2)

    db.add(AuditLog(
        user_id=admin_user.id,
        loan_application_id=loan.id,
        action="LOAN_DEFAULTED",
        description=f"Loan #{loan.id} defaulted. Notes: {notes or ''}".strip(),
    ))
    db.add(BlockchainOutbox(
        loan_id=loan.id,
        action="UPDATE_STATUS",
        payload=json.dumps({"status": "DEFAULTED", "application_hash": new_hash}),
        status=OutboxStatus.PENDING,
    ))
    db.commit()
    db.refresh(loan)

    try:
        blockchain_worker.process_pending_outbox(db, limit=5)
    except Exception:
        pass
    return loan
