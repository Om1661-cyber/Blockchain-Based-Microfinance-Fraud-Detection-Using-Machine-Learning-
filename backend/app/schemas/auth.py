"""
Authentication Pydantic Schemas
===============================
Request and response models for user registration, login, JWT token delivery,
and authenticated profile inspection. Password hashes are strictly omitted
from all response models.
"""

from datetime import datetime
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from app.models.user import UserRole


class UserRegisterRequest(BaseModel):
    """
    Public registration request schema.
    New accounts strictly default to BORROWER; role selection is not exposed.
    """
    name: str = Field(..., min_length=2, max_length=120, description="Full name")
    email: EmailStr = Field(..., description="Valid email address")
    password: str = Field(..., min_length=8, max_length=128, description="Account password (minimum 8 characters)")


class UserLoginRequest(BaseModel):
    """
    Login credential request schema.
    """
    email: EmailStr = Field(..., description="Account email address")
    password: str = Field(..., min_length=1, description="Account password")


class UserProfileResponse(BaseModel):
    """
    Safe public/authenticated user profile response.
    Never exposes passwords or password hashes.
    """
    id: int
    name: str
    email: EmailStr
    role: UserRole
    created_at: datetime
    wallet_address: str | None = None

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    """
    JWT Access Token, optional Refresh Token, and authenticated session details.
    """
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    role: UserRole
    id: int
    name: str
    email: EmailStr
    wallet_address: str | None = None


class RefreshTokenRequest(BaseModel):
    refresh_token: str
