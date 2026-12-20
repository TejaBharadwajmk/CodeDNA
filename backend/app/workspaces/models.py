from typing import Literal
from pydantic import BaseModel, Field

WorkspaceRole = Literal["OWNER", "ADMIN", "DEVELOPER", "VIEWER"]


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WorkspaceUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)


class WorkspaceDeleteRequest(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=120)


class MemberAddRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    role: WorkspaceRole = "DEVELOPER"


class MemberRoleUpdate(BaseModel):
    role: WorkspaceRole
