"""
Authentication API Endpoints
============================
Public registration and login endpoints, token refresh and revocation,
plus authenticated profile inspection (/me).
"""

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_role
from app.core.security import create_access_token
from app.database.database import get_db
from app.models.user import User, UserRole
from app.schemas.auth import (
    TokenResponse,
    UserLoginRequest,
    UserProfileResponse,
    UserRegisterRequest,
    RefreshTokenRequest,
)
from app.services import auth_service

router = APIRouter()


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new borrower account",
)
def register(
    user_in: UserRegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Registers a new borrower account with password strength validation and bcrypt hashing.
    Issues initial access token and rotating refresh token.
    """
    existing_user = auth_service.get_user_by_email(db, user_in.email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    user = auth_service.create_user(db, user_in, role=UserRole.BORROWER, ip_address=ip, user_agent=ua)
    access_token = create_access_token(subject=user.id, role=user.role.value)
    refresh_token = auth_service.create_refresh_token(db=db, user_id=user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
        id=user.id,
        name=user.name,
        email=user.email,
        wallet_address=user.wallet_address,
    )


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and receive JWT access token + refresh token",
)
def login(
    login_in: UserLoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """
    Authenticates email and password with rate-limiting and temporary account lockout.
    Returns signed JWT access token and rotating refresh token.
    """
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    user, msg = auth_service.authenticate_user(
        db=db,
        email=login_in.email,
        password=login_in.password,
        ip_address=ip,
        user_agent=ua,
    )
    if not user:
        if "locked" in msg.lower():
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=msg,
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(subject=user.id, role=user.role.value)
    refresh_token = auth_service.create_refresh_token(db=db, user_id=user.id)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        role=user.role,
        id=user.id,
        name=user.name,
        email=user.email,
        wallet_address=user.wallet_address,
    )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Rotate refresh token and receive a new access token",
)
def refresh_token_endpoint(
    req: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    """Rotates refresh token and issues a new access token."""
    user, new_access_token, new_refresh_token = auth_service.rotate_refresh_token(
        db=db,
        raw_token=req.refresh_token,
    )

    return TokenResponse(
        access_token=new_access_token,
        refresh_token=new_refresh_token,
        token_type="bearer",
        role=user.role,
        id=user.id,
        name=user.name,
        email=user.email,
        wallet_address=user.wallet_address,
    )


@router.post(
    "/revoke",
    status_code=status.HTTP_200_OK,
    summary="Revoke a refresh token (Logout)",
)
def revoke_token_endpoint(
    req: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    """Revokes a refresh token immediately."""
    revoked = auth_service.revoke_refresh_token(db=db, raw_token=req.refresh_token)
    return {"status": "success", "revoked": revoked}


@router.get(
    "/admin-check",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Role-based authorization check (ADMIN only)",
)
def admin_check(
    current_admin: User = Depends(require_role(UserRole.ADMIN)),
):
    """
    Verifies that the caller possesses ADMIN role privileges.
    Returns HTTP 403 Forbidden for BORROWER users.
    """
    return current_admin


@router.get(
    "/me",
    response_model=UserProfileResponse,
    summary="Get authenticated user profile",
)
def get_current_user_profile(
    current_user: User = Depends(get_current_user),
):
    """Returns safe user profile for authenticated session."""
    return current_user
