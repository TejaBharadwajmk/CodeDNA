from typing import Any, Literal
from pydantic import BaseModel, Field

ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "EXPIRED", "CONSUMED"]


class ApprovalDecisionRequest(BaseModel):
    decision_note: str | None = Field(default=None, max_length=500)


class ApprovalRecord(BaseModel):
    id: str
    workspace_id: str | None = None
    task_id: str
    tool_name: str
    arguments_hash: str
    arguments_preview: dict[str, Any]
    policy_id: str | None = None
    reason: str
    status: ApprovalStatus
    created_at: str
    expires_at: str
    decided_at: str | None = None
    decided_by: str | None = None
    decision_note: str | None = None
    used_at: str | None = None
