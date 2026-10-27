"""Group Lending Pydantic Schemas"""

from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict


class GroupCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100, description="Cooperative Group Name")


class GroupMemberAdd(BaseModel):
    user_id: int = Field(..., description="User ID of member to add")


class GroupMemberResponse(BaseModel):
    id: int
    group_id: int
    user_id: int
    joined_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GroupResponse(BaseModel):
    id: int
    name: str
    leader_id: int
    created_at: datetime
    updated_at: datetime
    members: Optional[List[GroupMemberResponse]] = None

    model_config = ConfigDict(from_attributes=True)
