import re
from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator

PolicyDecision = Literal["ALLOW", "DENY", "REQUIRE_APPROVAL"]


class PolicyConditions(BaseModel):
    """Optional argument-level conditions evaluated when matching a policy."""

    argument_equals: dict[str, Any] = Field(default_factory=dict)
    argument_contains: dict[str, str] = Field(default_factory=dict)
    argument_regex: dict[str, str] = Field(default_factory=dict)
    allowed_domains: list[str] = Field(default_factory=list)
    blocked_domains: list[str] = Field(default_factory=list)
    max_length: dict[str, int] = Field(default_factory=dict)

    @field_validator("argument_regex")
    @classmethod
    def validate_regex_patterns(cls, value: dict[str, str]) -> dict[str, str]:
        for arg_name, pattern in value.items():
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"Invalid regex for argument '{arg_name}': {exc}") from exc
        return value

    @field_validator("max_length")
    @classmethod
    def validate_max_lengths(cls, value: dict[str, int]) -> dict[str, int]:
        for arg_name, limit in value.items():
            if limit < 0:
                raise ValueError(f"max_length for '{arg_name}' must be non-negative")
        return value


class PolicyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    task_id: str = Field(default="*", min_length=1, max_length=128)
    tool_name: str = Field(min_length=1, max_length=128)
    decision: PolicyDecision
    enabled: bool = True
    priority: int = Field(default=100, ge=0, le=10000)
    reason: str = Field(min_length=1, max_length=500)
    conditions: PolicyConditions = Field(default_factory=PolicyConditions)


class PolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    task_id: str | None = Field(default=None, min_length=1, max_length=128)
    tool_name: str | None = Field(default=None, min_length=1, max_length=128)
    decision: PolicyDecision | None = None
    enabled: bool | None = None
    priority: int | None = Field(default=None, ge=0, le=10000)
    reason: str | None = Field(default=None, min_length=1, max_length=500)
    conditions: PolicyConditions | None = None


class PolicyRecord(BaseModel):
    id: str
    workspace_id: str | None = None
    name: str
    task_id: str
    tool_name: str
    decision: PolicyDecision
    enabled: bool
    priority: int
    reason: str
    conditions: PolicyConditions
    created_at: str
    updated_at: str


class PolicyEvaluationResult(BaseModel):
    decision: PolicyDecision
    policy_id: str | None = None
    policy_name: str | None = None
    reason: str
