import json
from typing import Any

from app.database.db import save_audit_log
from app.security.auth import redact_arguments


def log_event(
    task_id: str | None,
    tool_name: str,
    decision: str,
    reason: str,
    policy_id: str | None = None,
    approval_id: str | None = None,
    arguments: dict[str, Any] | None = None,
    workspace_id: str | None = None,
) -> None:
    """
    Record an AI agent security event with redacted argument preview.

    decision: ALLOW, BLOCK, or PENDING_APPROVAL
    """
    preview_json: str | None = None
    if arguments is not None:
        preview_json = json.dumps(redact_arguments(arguments), ensure_ascii=False)

    save_audit_log(
        task_id=task_id,
        tool_name=tool_name,
        decision=decision,
        reason=reason,
        policy_id=policy_id,
        approval_id=approval_id,
        arguments_preview=preview_json,
        workspace_id=workspace_id,
    )
