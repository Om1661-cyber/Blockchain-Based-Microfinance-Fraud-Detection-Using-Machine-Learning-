"""
Authentication API Endpoints
============================
Public registration and login endpoints, plus authenticated profile endpoint (/me).
"""

from fastapi import APIRouter, Depends, HTTPException, status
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
    db: Session = Depends(get_db),
):
    """
    Registers a new borrower account with bcrypt password hashing.
    Public registration strictly assigns BORROWER role.
    """
    existing_user = auth_service.get_user_by_email(db, user_in.email)
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    user = auth_service.create_user(db, user_in, role=UserRole.BORROWER)
    token = create_access_token(subject=user.id, role=user.role.value)

    return TokenResponse(
        access_token=token,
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
    summary="Authenticate user and receive JWT bearer token",
)
def login(
    login_in: UserLoginRequest,
    db: Session = Depends(get_db),
):
    """
    Authenticates email and password.
    Returns signed JWT access token and logs audit trial.
    """
    user, _ = auth_service.authenticate_user(
        db=db,
        email=login_in.email,
        password=login_in.password,
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_access_token(subject=user.id, role=user.role.value)

    return TokenResponse(
        access_token=token,
        token_type="bearer",
        role=user.role,
        id=user.id,
        name=user.name,
        email=user.email,
        wallet_address=user.wallet_address,
    )


@router.get(
    "/me",
    response_model=UserProfileResponse,
    status_code=status.HTTP_200_OK,
    summary="Get current authenticated user profile",
)
def get_me(
    current_user: User = Depends(get_current_user),
):
    """
    Returns profile information of the currently authenticated user based on JWT Bearer token.
    Never exposes passwords or password hashes.
    """
    return current_user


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

