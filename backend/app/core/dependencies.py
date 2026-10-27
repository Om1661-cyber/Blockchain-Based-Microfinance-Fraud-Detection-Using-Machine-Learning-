"""
FastAPI Security Dependencies & Role-Based Authorization
========================================================
Provides reusable dependency injectors for Bearer token extraction,
cryptographic JWT validation, active user lookup, and role enforcement.
"""

from typing import List, Optional, Union
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import jwt
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.database.database import get_db
from app.models.user import User, UserRole
from app.services import auth_service

# HTTPBearer scheme provides clean JWT Bearer token authentication in Swagger UI
http_bearer = HTTPBearer(auto_error=False)
oauth2_scheme = http_bearer  # Backward-compatibility alias


def get_current_user(
    auth: Optional[HTTPAuthorizationCredentials] = Depends(http_bearer),
    db: Session = Depends(get_db),
) -> User:
    """
    Validates incoming Bearer JWT, decodes claims, and loads the active User.
    Raises HTTP 401 Unauthorized if token is expired, malformed, or user is not found.
    """
    if not auth or not auth.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated. Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth.credentials

    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    expired_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token has expired. Please log in again.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)
        user_id_str: str = payload.get("sub")
        if user_id_str is None:
            raise credentials_exception
        user_id = int(user_id_str)
    except jwt.ExpiredSignatureError:
        raise expired_exception
    except (jwt.InvalidTokenError, ValueError):
        raise credentials_exception

    user = auth_service.get_user_by_id(db, user_id=user_id)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User belonging to this token no longer exists",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def require_role(*allowed_roles: Union[UserRole, str]):
    """
    Role-based access control dependency factory.
    Enforces that the current authenticated user possesses one of the allowed roles.
    Raises HTTP 403 Forbidden on insufficient privileges.
    """
    normalized_roles = [
        r.value if isinstance(r, UserRole) else str(r) for r in allowed_roles
    ]

    def role_checker(current_user: User = Depends(get_current_user)) -> User:
        user_role = (
            current_user.role.value
            if isinstance(current_user.role, UserRole)
            else str(current_user.role)
        )
        if user_role not in normalized_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied: Requires one of the following roles: {normalized_roles}",
            )
        return current_user

    return role_checker


def get_current_admin_user(current_user: User = Depends(require_role(UserRole.ADMIN))) -> User:
    """Dependency that ensures the authenticated user is an ADMIN."""
    return current_user
