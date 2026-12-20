from typing import Any, Literal
from pydantic import BaseModel, Field


class TaskCreated(BaseModel):
    task_id: str
    name: str
    access_token: str
    scopes: list[str]


class TaskInfo(BaseModel):
    task_id: str
    name: str
    scopes: list[str]
    is_revoked: bool
    created_at: str


class ToolInfo(BaseModel):
    name: str
    required_scope: str
    description: str


class ToolExecutionResult(BaseModel):
    decision: Literal["ALLOW", "PENDING_APPROVAL"]
    task_id: str
    tool: str
    policy_id: str | None = None
    approval_id: str | None = None
    status: str | None = None
    expires_at: str | None = None
    reason: str | None = None
    result: dict[str, Any] | None = None


class AuditLogEntry(BaseModel):
    id: int
    task_id: str | None = None
    tool_name: str
    decision: str
    reason: str
    policy_id: str | None = None
    approval_id: str | None = None
    arguments_preview: Any = None
    created_at: str = Field(...)
