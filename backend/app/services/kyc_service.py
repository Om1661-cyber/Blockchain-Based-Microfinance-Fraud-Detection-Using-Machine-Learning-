"""
Borrower Identity & KYC Management Service
==========================================
Manages borrower identity verification, encrypted profile storage at rest,
and deterministic HMAC-SHA256 deduplication to prevent multi-account registration.
"""

from datetime import datetime, timezone
import hashlib
from typing import Dict, List, Optional, Any
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.borrower_profile import BorrowerProfile, KYCStatus
from app.core.encryption import encrypt_field, decrypt_field, compute_hmac


class KYCService:
    @staticmethod
    def submit_or_update_kyc(
        db: Session,
        user_id: int,
        full_name: str,
        phone: str,
        national_id: str,
    ) -> BorrowerProfile:
        """
        Submits or updates borrower KYC profile.
        - Computes national_id_hmac; rejects submission if national ID belongs to another user.
        - Encrypts sensitive fields (full_name, phone) at rest.
        - Computes phone_hash for cross-account fraud correlation.
        """
        if not full_name.strip() or not phone.strip() or not national_id.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Full name, phone number, and national ID number are required.",
            )

        national_id_hmac = compute_hmac(national_id)
        phone_hash = hashlib.sha256(phone.strip().encode("utf-8")).hexdigest()

        # Check if national ID already belongs to another user
        conflict = (
            db.query(BorrowerProfile)
            .filter(
                BorrowerProfile.national_id_hmac == national_id_hmac,
                BorrowerProfile.user_id != user_id,
            )
            .first()
        )
        if conflict:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This national ID is already registered to another borrower account.",
            )

        encrypted_name = encrypt_field(full_name)
        encrypted_phone = encrypt_field(phone)

        profile = db.query(BorrowerProfile).filter(BorrowerProfile.user_id == user_id).first()
        if profile:
            profile.full_name_encrypted = encrypted_name
            profile.phone_encrypted = encrypted_phone
            profile.phone_hash = phone_hash
            profile.national_id_hmac = national_id_hmac
            profile.kyc_status = KYCStatus.PENDING
            profile.rejection_reason = None
            profile.kyc_verified_at = None
            profile.kyc_verified_by = None
        else:
            profile = BorrowerProfile(
                user_id=user_id,
                full_name_encrypted=encrypted_name,
                phone_encrypted=encrypted_phone,
                phone_hash=phone_hash,
                national_id_hmac=national_id_hmac,
                kyc_status=KYCStatus.PENDING,
            )
            db.add(profile)

        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def get_profile_by_user_id(db: Session, user_id: int) -> Optional[BorrowerProfile]:
        return db.query(BorrowerProfile).filter(BorrowerProfile.user_id == user_id).first()

    @staticmethod
    def get_profile_by_id(db: Session, profile_id: int) -> Optional[BorrowerProfile]:
        return db.query(BorrowerProfile).filter(BorrowerProfile.id == profile_id).first()

    @staticmethod
    def decrypt_profile_data(profile: BorrowerProfile) -> Dict[str, Any]:
        """Safely decrypts full name and phone number for authorized presentation."""
        return {
            "id": profile.id,
            "user_id": profile.user_id,
            "full_name": decrypt_field(profile.full_name_encrypted),
            "phone": decrypt_field(profile.phone_encrypted),
            "national_id_hmac": profile.national_id_hmac,
            "kyc_status": profile.kyc_status.value if hasattr(profile.kyc_status, "value") else str(profile.kyc_status),
            "kyc_verified_at": profile.kyc_verified_at,
            "kyc_verified_by": profile.kyc_verified_by,
            "rejection_reason": profile.rejection_reason,
            "created_at": profile.created_at,
            "updated_at": profile.updated_at,
        }

    @staticmethod
    def verify_kyc(db: Session, profile_id: int, admin_id: int) -> BorrowerProfile:
        profile = db.query(BorrowerProfile).filter(BorrowerProfile.id == profile_id).first()
        if not profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Borrower KYC profile not found.")

        profile.kyc_status = KYCStatus.VERIFIED
        profile.kyc_verified_at = datetime.now(timezone.utc)
        profile.kyc_verified_by = admin_id
        profile.rejection_reason = None
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def reject_kyc(db: Session, profile_id: int, admin_id: int, reason: str) -> BorrowerProfile:
        profile = db.query(BorrowerProfile).filter(BorrowerProfile.id == profile_id).first()
        if not profile:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Borrower KYC profile not found.")

        profile.kyc_status = KYCStatus.REJECTED
        profile.kyc_verified_at = None
        profile.kyc_verified_by = admin_id
        profile.rejection_reason = reason
        db.commit()
        db.refresh(profile)
        return profile

    @staticmethod
    def is_phone_shared_across_users(db: Session, phone_hash: str, user_id: int) -> bool:
        """Checks whether the phone hash is registered under any other borrower account."""
        count = (
            db.query(BorrowerProfile)
            .filter(
                BorrowerProfile.phone_hash == phone_hash,
                BorrowerProfile.user_id != user_id,
            )
            .count()
        )
        return count > 0


kyc_service = KYCService()
