"""
Privacy & Consent Management API (DPDP Act Compliance)
======================================================
Exposes endpoints for:
1. Consent capture and withdrawal tracking.
2. Complete user data export (Right to Access / Data Portability).
3. PII Anonymization on request (Right to Erasure) preserving blockchain hashes.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.core.encryption import encrypt_field
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.borrower_profile import BorrowerProfile
from app.models.loan import LoanApplication
from app.models.security_compliance import ConsentRecord
from app.models.user import User
from app.services.kyc_service import kyc_service

router = APIRouter()


class ConsentRequest(BaseModel):
    consent_type: str  # DATA_PROCESSING, CREDIT_BUREAU, BLOCKCHAIN_ANCHORING
    granted: bool = True


@router.post(
    "/consent",
    summary="Record or update privacy consent (DPDP Act)",
)
def record_consent(
    consent_in: ConsentRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Records explicit borrower consent with client IP and User-Agent capture."""
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    existing = (
        db.query(ConsentRecord)
        .filter(
            ConsentRecord.user_id == current_user.id,
            ConsentRecord.consent_type == consent_in.consent_type.strip().upper(),
        )
        .order_by(ConsentRecord.id.desc())
        .first()
    )

    if existing and not consent_in.granted:
        existing.granted = False
        existing.withdrawn_at = datetime.now(timezone.utc)
        record = existing
    else:
        record = ConsentRecord(
            user_id=current_user.id,
            consent_type=consent_in.consent_type.strip().upper(),
            granted=consent_in.granted,
            ip_address=ip,
            user_agent=ua,
            created_at=datetime.now(timezone.utc),
        )
        db.add(record)

    db.add(AuditLog(
        user_id=current_user.id,
        action="CONSENT_RECORDED",
        description=f"Consent '{consent_in.consent_type}' set to {consent_in.granted} by {current_user.email}",
        ip_address=ip,
        user_agent=ua,
    ))
    db.commit()
    return {"status": "success", "consent_type": record.consent_type, "granted": record.granted}


@router.get(
    "/export",
    summary="Export all user personal and financial records (Data Portability)",
)
def export_user_data(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Exports a complete structured archive of all personal, KYC, loan, and consent
    records stored for the authenticated user under privacy regulations.
    """
    profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == current_user.id).first()
    profile_data = kyc_service.decrypt_profile_data(profile) if profile else None

    loans = db.query(LoanApplication).filter(LoanApplication.user_id == current_user.id).all()
    loans_data = []
    for l in loans:
        loans_data.append({
            "id": l.id,
            "amount": l.loan_amount,
            "duration_months": l.loan_duration_months,
            "purpose": l.purpose,
            "monthly_income": l.monthly_income,
            "employment_type": l.employment_type,
            "status": l.status.value,
            "credit_score": l.credit_score,
            "hash_version": l.hash_version,
            "created_at": str(l.created_at),
        })

    consents = db.query(ConsentRecord).filter(ConsentRecord.user_id == current_user.id).all()
    consents_data = [
        {
            "type": c.consent_type,
            "granted": c.granted,
            "created_at": str(c.created_at),
            "withdrawn_at": str(c.withdrawn_at) if c.withdrawn_at else None,
        }
        for c in consents
    ]

    return {
        "export_timestamp": datetime.now(timezone.utc).isoformat(),
        "user": {
            "id": current_user.id,
            "name": current_user.name,
            "email": current_user.email,
            "role": current_user.role.value,
            "wallet_address": current_user.wallet_address,
            "created_at": str(current_user.created_at),
        },
        "kyc_profile": profile_data,
        "loans": loans_data,
        "consent_history": consents_data,
    }


@router.post(
    "/anonymize",
    summary="Anonymize personal data on request (Right to Erasure / DPDP Act)",
)
def anonymize_user_personal_data(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Executes cryptographically sound personal data erasure:
    - Redacts user full name and email.
    - Re-encrypts KYC profile with anonymous placeholders.
    - Preserves financial loan features and immutable blockchain hashes, ensuring
      past fraud audit logs and smart contract verification remain 100% mathematically valid.
    """
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    user_id = current_user.id
    old_email = current_user.email

    # 1. Anonymize User table PII
    current_user.name = f"Redacted User #{user_id}"
    current_user.email = f"anonymized_{user_id}@redacted.local"
    current_user.wallet_address = None

    # 2. Anonymize Borrower Profile PII
    profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == user_id).first()
    if profile:
        profile.full_name_encrypted = encrypt_field(f"Redacted User #{user_id}")
        profile.phone_encrypted = encrypt_field("0000000000")
        profile.phone_hash = "0" * 64

    # 3. Log anonymization audit event
    db.add(AuditLog(
        user_id=user_id,
        action="USER_ANONYMIZED",
        description=f"Personal data for user #{user_id} (previously {old_email}) anonymized under Right to Erasure.",
        ip_address=ip,
        user_agent=ua,
    ))

    db.commit()

    return {
        "status": "success",
        "user_id": user_id,
        "message": (
            "Personal data successfully anonymized under DPDP Act / GDPR. "
            "Financial lifecycle records and on-chain blockchain hashes remain cryptographically preserved."
        ),
    }
