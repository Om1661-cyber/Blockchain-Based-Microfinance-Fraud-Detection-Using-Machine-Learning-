"""Borrower KYC Pydantic Schemas"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, ConfigDict
from app.models.borrower_profile import KYCStatus


class KYCSubmissionRequest(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=150, description="Full legal name")
    phone: str = Field(..., min_length=8, max_length=20, description="Primary mobile phone number")
    national_id: str = Field(..., min_length=4, max_length=50, description="Official National ID (Aadhaar/PAN/Voter ID)")


class KYCRejectRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500, description="Reason for rejecting KYC")


class KYCProfileResponse(BaseModel):
    id: int
    user_id: int
    full_name: str
    phone: str
    national_id_hmac: str
    kyc_status: str
    kyc_verified_at: Optional[datetime] = None
    kyc_verified_by: Optional[int] = None
    rejection_reason: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
