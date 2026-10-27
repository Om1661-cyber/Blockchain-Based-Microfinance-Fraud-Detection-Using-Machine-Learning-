"""
Group Lending REST Endpoints
============================
Provides peer-guarantee lending circles management: group creation, member additions,
and group discovery.
"""

from typing import List
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.dependencies import get_current_user
from app.database.database import get_db
from app.models.user import User
from app.schemas.group import GroupCreate, GroupMemberAdd, GroupResponse, GroupMemberResponse
from app.services.group_service import group_service

router = APIRouter(prefix="/groups", tags=["Group Lending"])


@router.post("/", response_model=GroupResponse, status_code=status.HTTP_201_CREATED)
def create_lending_group(
    group_in: GroupCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Creates a new peer lending group with the current user as group leader."""
    group = group_service.create_group(db, name=group_in.name, leader_id=current_user.id)
    return group


@router.post("/{group_id}/members", response_model=GroupMemberResponse, status_code=status.HTTP_201_CREATED)
def add_group_member(
    group_id: int,
    member_in: GroupMemberAdd,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Adds a verified borrower to the lending group."""
    member = group_service.add_member(db, group_id=group_id, user_id=member_in.user_id)
    return member


@router.get("/{group_id}", response_model=GroupResponse)
def get_group_details(
    group_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves lending group details and member rosters."""
    group = group_service.get_group(db, group_id=group_id)
    return group


@router.get("/", response_model=List[GroupResponse])
def list_my_groups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Lists lending groups associated with the authenticated user."""
    return group_service.list_groups(db, user_id=current_user.id)
