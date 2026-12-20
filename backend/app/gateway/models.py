from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

ScopeName = Literal[
    "notes:read",
    "notes:write",
    "db:read",
    "http:fetch",
    "gmail:read",
]


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    scopes: list[ScopeName] = Field(default_factory=list)
    expires_in_hours: int | None = Field(default=None, ge=1, le=8760)

    @field_validator("name")
    @classmethod
    def validate_non_blank_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Agent name must not be blank")
        return stripped


class ToolRequest(BaseModel):
    task_id: str | None = Field(default=None, min_length=1, max_length=128)
    tool_name: str = Field(min_length=1, max_length=128)
    arguments: dict[str, Any] = Field(default_factory=dict)
    approval_id: str | None = Field(default=None, min_length=1, max_length=128)
