"""Wallet-linking schemas. Private keys are never accepted by these endpoints."""
from datetime import datetime
from pydantic import BaseModel, Field


class WalletChallengeResponse(BaseModel):
    message: str
    expires_at: datetime


class WalletLinkRequest(BaseModel):
    address: str = Field(..., min_length=42, max_length=42)
    message: str = Field(..., min_length=1, max_length=600)
    signature: str = Field(..., min_length=10, max_length=300)


class WalletLinkResponse(BaseModel):
    linked: bool
    wallet_address: str
    message: str
