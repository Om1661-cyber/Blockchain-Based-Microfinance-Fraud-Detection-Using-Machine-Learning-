"""
Borrower KYC REST Endpoints
===========================
Handles borrower KYC submissions, profile lookups, and administrative verification/rejection.
"""

from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user, get_current_admin_user
from app.database.database import get_db
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.models.user import User
from app.schemas.kyc import KYCSubmissionRequest, KYCRejectRequest, KYCProfileResponse
from app.services.kyc_service import kyc_service

router = APIRouter(prefix="/kyc", tags=["KYC & Borrower Identity"])


@router.post("/", response_model=KYCProfileResponse, status_code=status.HTTP_201_CREATED)
def submit_borrower_kyc(
    kyc_in: KYCSubmissionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Submits or updates borrower KYC profile.
    Sensitive details (full name, phone) are encrypted at rest with Fernet.
    National ID is one-way hashed via HMAC-SHA256 to guarantee unique registration without storing raw PII.
    """
    profile = kyc_service.submit_or_update_kyc(
        db=db,
        user_id=current_user.id,
        full_name=kyc_in.full_name,
        phone=kyc_in.phone,
        national_id=kyc_in.national_id,
    )
    return kyc_service.decrypt_profile_data(profile)


@router.get("/me", response_model=KYCProfileResponse)
def get_my_kyc_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves the authenticated borrower's KYC verification status and decrypted profile."""
    profile = kyc_service.get_profile_by_user_id(db, current_user.id)
    if not profile:
        return {
            "id": 0,
            "user_id": current_user.id,
            "full_name": current_user.name,
            "phone": "",
            "national_id_hmac": "",
            "kyc_status": "PENDING",
            "kyc_verified_at": None,
            "kyc_verified_by": None,
            "rejection_reason": None,
            "created_at": current_user.created_at,
            "updated_at": current_user.updated_at,
        }
    return kyc_service.decrypt_profile_data(profile)


@router.get("/pending", response_model=List[KYCProfileResponse])
def get_pending_kyc_profiles(
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    """Lists all pending KYC profiles awaiting administrative review."""
    pending_profiles = (
        db.query(BorrowerProfile)
        .filter(BorrowerProfile.kyc_status == KYCStatus.PENDING)
        .order_by(BorrowerProfile.created_at.asc())
        .all()
    )
    return [kyc_service.decrypt_profile_data(p) for p in pending_profiles]


@router.patch("/{profile_id}/verify", response_model=KYCProfileResponse)
def verify_borrower_kyc(
    profile_id: int,
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    """Admin endpoint to approve and verify a borrower's KYC identity."""
    profile = kyc_service.verify_kyc(db, profile_id, current_admin.id)
    return kyc_service.decrypt_profile_data(profile)


@router.patch("/{profile_id}/reject", response_model=KYCProfileResponse)
def reject_borrower_kyc(
    profile_id: int,
    reject_in: KYCRejectRequest,
    current_admin: User = Depends(get_current_admin_user),
    db: Session = Depends(get_db),
):
    """Admin endpoint to reject a borrower's KYC submission with a documented reason."""
    profile = kyc_service.reject_kyc(db, profile_id, current_admin.id, reject_in.reason)
    return kyc_service.decrypt_profile_data(profile)
