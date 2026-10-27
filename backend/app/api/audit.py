"""
Audit Logging and Compliance API
================================
Provides append-only, read-only audit log inspection for auditors, regulators,
and platform administrators.
"""

from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, Query, HTTPException, status
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_role
from app.database.database import get_db
from app.models.audit_log import AuditLog
from app.models.user import User, UserRole

router = APIRouter()


class AuditLogResponse(BaseModel):
    id: int
    user_id: Optional[int]
    loan_application_id: Optional[int]
    action: str
    description: str
    ip_address: Optional[str] = None
    user_agent: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class PaginatedAuditLogResponse(BaseModel):
    total: int
    page: int
    page_size: int
    pages: int
    items: List[AuditLogResponse]


@router.get(
    "/",
    response_model=PaginatedAuditLogResponse,
    summary="List immutable system audit logs (Auditor, Regulator, Admin)",
)
def list_audit_logs(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    action: Optional[str] = Query(None, description="Filter by audit action"),
    user_id: Optional[int] = Query(None, description="Filter by actor user ID"),
    loan_id: Optional[int] = Query(None, description="Filter by loan application ID"),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_role(UserRole.AUDITOR, UserRole.REGULATOR, UserRole.ADMIN)),
):
    """
    Returns paginated append-only system audit logs.
    Authorized for compliance officers, external auditors, and regulators.
    """
    query = db.query(AuditLog)
    if action:
        query = query.filter(AuditLog.action == action.strip().upper())
    if user_id:
        query = query.filter(AuditLog.user_id == user_id)
    if loan_id:
        query = query.filter(AuditLog.loan_application_id == loan_id)

    total = query.count()
    offset = (page - 1) * page_size
    items = query.order_by(AuditLog.id.desc()).offset(offset).limit(page_size).all()
    pages = max(1, (total + page_size - 1) // page_size)

    return PaginatedAuditLogResponse(
        total=total,
        page=page,
        page_size=page_size,
        pages=pages,
        items=items,
    )
