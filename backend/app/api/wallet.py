"""Authenticated wallet linking using a one-time signed challenge."""
from datetime import datetime, timedelta, timezone
import secrets

from eth_account import Account
from eth_account.messages import encode_defunct
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.wallet import WalletChallengeResponse, WalletLinkRequest, WalletLinkResponse
from web3 import Web3

router = APIRouter()
CHALLENGE_TTL_MINUTES = 5


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware_utc(value: datetime) -> datetime:
    # Some SQL drivers return timezone-naive datetimes even for timezone columns.
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


@router.post("/challenge", response_model=WalletChallengeResponse)
def create_wallet_challenge(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a short-lived challenge so the server can verify wallet ownership."""
    now = _utc_now()
    expires_at = now + timedelta(minutes=CHALLENGE_TTL_MINUTES)
    nonce = secrets.token_urlsafe(24)
    message = (
        "JanSeva Microfinance Wallet Link\n"
        f"User ID: {current_user.id}\n"
        f"Address linking requested at: {now.isoformat()}\n"
        f"Nonce: {nonce}\n"
        f"Expires at: {expires_at.isoformat()}\n"
        "Sign this message to prove control of this wallet. This does not authorize a loan or transfer funds."
    )
    current_user.wallet_challenge_message = message
    current_user.wallet_challenge_expires_at = expires_at
    db.add(current_user)
    db.commit()
    return WalletChallengeResponse(message=message, expires_at=expires_at)


@router.post("/link", response_model=WalletLinkResponse)
def link_wallet(
    payload: WalletLinkRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Verify a wallet signature and bind the address to the authenticated user."""
    if not Web3.is_address(payload.address):
        raise HTTPException(status_code=400, detail="Invalid Ethereum wallet address")

    expected_message = current_user.wallet_challenge_message
    expires_at = current_user.wallet_challenge_expires_at
    if not expected_message or not expires_at:
        raise HTTPException(status_code=400, detail="Request a new wallet challenge first")
    if _as_aware_utc(expires_at) <= _utc_now():
        current_user.wallet_challenge_message = None
        current_user.wallet_challenge_expires_at = None
        db.commit()
        raise HTTPException(status_code=400, detail="Wallet challenge expired; request a new one")
    if payload.message != expected_message:
        raise HTTPException(status_code=400, detail="Wallet challenge does not match the issued challenge")

    try:
        recovered = Account.recover_message(
            encode_defunct(text=expected_message),
            signature=payload.signature,
        )
        recovered = Web3.to_checksum_address(recovered)
        submitted = Web3.to_checksum_address(payload.address)
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid wallet signature")

    if recovered != submitted:
        raise HTTPException(status_code=400, detail="Signature does not belong to the submitted wallet address")

    other_user = db.query(User).filter(
        User.wallet_address == submitted, User.id != current_user.id
    ).first()
    if other_user:
        raise HTTPException(status_code=409, detail="This wallet is already linked to another account")

    current_user.wallet_address = submitted
    current_user.wallet_challenge_message = None  # one-time challenge; prevents replay
    current_user.wallet_challenge_expires_at = None
    db.add(current_user)
    db.add(AuditLog(
        user_id=current_user.id,
        action="WALLET_LINKED",
        description=f"Wallet address {submitted} was linked after signature verification.",
    ))
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="Wallet could not be linked; it may already be in use")
    db.refresh(current_user)
    return WalletLinkResponse(
        linked=True,
        wallet_address=current_user.wallet_address,
        message="Wallet ownership verified and linked to your application account.",
    )
