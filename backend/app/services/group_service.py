"""
Group Lending Management Service
================================
Supports peer-guarantee lending circles where borrowers organize into
cooperative microfinance groups with a designated group leader.
"""

from typing import List, Optional
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from app.models.group import Group, GroupMember
from app.models.user import User


class GroupService:
    @staticmethod
    def create_group(db: Session, name: str, leader_id: int) -> Group:
        leader = db.query(User).filter(User.id == leader_id).first()
        if not leader:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group leader user not found.")

        group = Group(name=name.strip(), leader_id=leader_id)
        db.add(group)
        db.flush()

        # Leader is automatically the first member
        membership = GroupMember(group_id=group.id, user_id=leader_id)
        db.add(membership)
        db.commit()
        db.refresh(group)
        return group

    @staticmethod
    def add_member(db: Session, group_id: int, user_id: int) -> GroupMember:
        group = db.query(Group).filter(Group.id == group_id).first()
        if not group:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group not found.")

        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

        existing = (
            db.query(GroupMember)
            .filter(GroupMember.group_id == group_id, GroupMember.user_id == user_id)
            .first()
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="User is already a member of this lending group.",
            )

        member = GroupMember(group_id=group_id, user_id=user_id)
        db.add(member)
        db.commit()
        db.refresh(member)
        return member

    @staticmethod
    def get_group(db: Session, group_id: int) -> Optional[Group]:
        return db.query(Group).filter(Group.id == group_id).first()

    @staticmethod
    def list_groups(db: Session, user_id: Optional[int] = None) -> List[Group]:
        if user_id:
            # Groups where user is leader or member
            return (
                db.query(Group)
                .join(GroupMember, Group.id == GroupMember.group_id)
                .filter(GroupMember.user_id == user_id)
                .all()
            )
        return db.query(Group).all()


group_service = GroupService()
