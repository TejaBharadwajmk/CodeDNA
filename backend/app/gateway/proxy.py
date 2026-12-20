import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from app.approvals.service import (
    ApprovalConflictError,
    ApprovalSecurityError,
    create_approval_request,
    verify_and_consume_approval,
)
from app.audit.logger import log_event
from app.database.db import (
    get_task,
    get_task_by_token_hash,
    record_task_usage,
    revoke_task,
    save_task,
    update_task_token_hash,
)
from app.gateway.registry import TOOL_REGISTRY
from app.policy.engine import evaluate_policy


class InvalidCredentialsError(PermissionError):
    """Raised when task identity or access token authentication fails."""


def create_task_record(
    name: str,
    scopes: list[str],
    expires_in_hours: int | None = None,
    workspace_id: str | None = None,
    description: str | None = None,
) -> dict[str, Any]:
    task_id = str(uuid4())
    token = secrets.token_urlsafe(32)

    # Store only the SHA-256 token hash
    token_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()
    expires_at = (
        (datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)).isoformat()
        if expires_in_hours is not None
        else None
    )

    save_task(
        task_id=task_id,
        name=name,
        scopes=scopes,
        token_hash=token_hash,
        expires_at=expires_at,
        workspace_id=workspace_id,
        description=description,
    )

    return {
        "task_id": task_id,
        "workspace_id": workspace_id,
        "name": name,
        "description": description,
        "access_token": token,
        "scopes": scopes,
        "expires_at": expires_at,
    }


def rotate_task_token(
    task_id: str,
    expires_in_hours: int | None = None,
    workspace_id: str | None = None,
) -> dict[str, Any]:
    task = get_task(task_id)
    if task is None or (workspace_id is not None and task.get("workspace_id") != workspace_id):
        raise ValueError("Unknown task identity")
    if task["is_revoked"]:
        raise PermissionError("Cannot rotate token for a revoked task")

    new_token = secrets.token_urlsafe(32)
    new_hash = hashlib.sha256(new_token.encode("utf-8")).hexdigest()
    expires_at = (
        (datetime.now(timezone.utc) + timedelta(hours=expires_in_hours)).isoformat()
        if expires_in_hours is not None
        else None
    )

    updated = update_task_token_hash(task_id, new_hash, expires_at=expires_at)
    if not updated:
        raise ValueError("Failed to rotate task token")

    return {
        "task_id": task_id,
        "access_token": new_token,
        "expires_at": expires_at,
    }


def revoke_task_access(task_id: str, workspace_id: str | None = None) -> dict[str, Any]:
    task = get_task(task_id)
    if task is None or (workspace_id is not None and task.get("workspace_id") != workspace_id):
        raise ValueError("Unknown task identity")

    if task["is_revoked"]:
        return {
            "task_id": task_id,
            "status": "ALREADY_REVOKED",
            "message": "Task access was already revoked",
        }

    revoke_task(task_id)
    return {
        "task_id": task_id,
        "status": "REVOKED",
        "message": "Task access revoked successfully",
    }


def execute_tool_request(
    task_id: str | None,
    token: str,
    tool_name: str,
    arguments: dict[str, Any],
    approval_id: str | None = None,
) -> dict[str, Any]:
    """
    Central Zero-Trust tool execution pipeline:
      1. Task identity lookup
      2. Token validation
      3. Revocation validation
      4. Tool lookup and argument validation
      5. Scope authorization
      6. Policy evaluation
      7. Approval handling
      8. Tool execution
      9. Audit logging
    """
    supplied_hash = hashlib.sha256(token.encode("utf-8")).hexdigest()

    # 1. Task identity lookup
    if task_id is not None:
        task = get_task(task_id)
        if task is None:
            log_event(
                task_id=task_id,
                tool_name=tool_name,
                decision="BLOCK",
                reason="Unknown task identity",
                approval_id=approval_id,
                arguments=arguments,
            )
            raise InvalidCredentialsError("Unknown task identity")
    else:
        task = get_task_by_token_hash(supplied_hash)
        if task is None:
            log_event(
                task_id=None,
                tool_name=tool_name,
                decision="BLOCK",
                reason="Invalid task credentials",
                approval_id=approval_id,
                arguments=arguments,
            )
            raise InvalidCredentialsError("Invalid task credentials")

    resolved_task_id = str(task["task_id"])
    workspace_id = task.get("workspace_id")

    # 2. Token validation
    if not hmac.compare_digest(supplied_hash, task["token_hash"]):
        log_event(
            task_id=resolved_task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason="Invalid task credentials",
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise InvalidCredentialsError("Invalid task credentials")

    task_id = resolved_task_id

    # 3. Revocation & expiration validation
    if task["is_revoked"]:
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason="Task access token has been revoked",
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise PermissionError("BLOCKED: Task access token has been revoked")

    if task.get("expires_at") and task["expires_at"] <= datetime.now(timezone.utc).isoformat():
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason="Task access token has expired",
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise InvalidCredentialsError("Task access token has expired")

    # 4. Tool lookup and argument validation
    tool = TOOL_REGISTRY.get(tool_name)
    if tool is None:
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason="Unknown tool",
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise KeyError(f"Unknown tool: {tool_name}")

    validator = tool.get("validator")
    if validator is not None:
        try:
            validator(arguments)
        except (ValueError, PermissionError) as exc:
            log_event(
                task_id=task_id,
                tool_name=tool_name,
                decision="BLOCK",
                reason=f"Validation failed: {exc}",
                approval_id=approval_id,
                arguments=arguments,
                workspace_id=workspace_id,
            )
            raise

    # 5. Scope authorization
    required_scope = tool["required_scope"]
    if required_scope not in task["scopes"]:
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason=f"Missing required permission: {required_scope}",
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise PermissionError(
            f"BLOCKED: Task does not have {required_scope} permission"
        )

    # 6. Policy evaluation (DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY)
    policy_result = evaluate_policy(
        task_id=task_id,
        tool_name=tool_name,
        arguments=arguments,
        workspace_id=workspace_id,
    )

    if policy_result.decision == "DENY":
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason=policy_result.reason,
            policy_id=policy_result.policy_id,
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise PermissionError(f"BLOCKED by policy: {policy_result.reason}")

    # 7. Approval handling
    if policy_result.decision == "REQUIRE_APPROVAL" and not approval_id:
        approval = create_approval_request(
            task_id=task_id,
            tool_name=tool_name,
            arguments=arguments,
            policy_id=policy_result.policy_id,
            reason=policy_result.reason,
            workspace_id=workspace_id,
        )
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="PENDING_APPROVAL",
            reason=policy_result.reason,
            policy_id=policy_result.policy_id,
            approval_id=approval.id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        return {
            "decision": "PENDING_APPROVAL",
            "task_id": task_id,
            "tool": tool_name,
            "approval_id": approval.id,
            "status": approval.status,
            "expires_at": approval.expires_at,
            "policy_id": policy_result.policy_id,
            "reason": policy_result.reason,
        }

    if approval_id is not None:
        try:
            verify_and_consume_approval(
                approval_id=approval_id,
                task_id=task_id,
                tool_name=tool_name,
                arguments=arguments,
            )
        except (ApprovalConflictError, ApprovalSecurityError) as exc:
            log_event(
                task_id=task_id,
                tool_name=tool_name,
                decision="BLOCK",
                reason=str(exc),
                policy_id=policy_result.policy_id,
                approval_id=approval_id,
                arguments=arguments,
                workspace_id=workspace_id,
            )
            raise

    # 8. Tool execution
    try:
        if tool_name in (
            "list_notes",
            "create_note",
            "query_database",
            "gmail_list_messages",
            "gmail_get_message",
        ):
            result = tool["handler"](arguments, workspace_id=workspace_id)
        else:
            result = tool["handler"](arguments)
    except Exception as exc:
        log_event(
            task_id=task_id,
            tool_name=tool_name,
            decision="BLOCK",
            reason=f"Tool execution failed: {exc}",
            policy_id=policy_result.policy_id,
            approval_id=approval_id,
            arguments=arguments,
            workspace_id=workspace_id,
        )
        raise

    # 9. Audit logging & telemetry for successful execution
    record_task_usage(task_id)
    log_event(
        task_id=task_id,
        tool_name=tool_name,
        decision="ALLOW",
        reason=policy_result.reason,
        policy_id=policy_result.policy_id,
        approval_id=approval_id,
        arguments=arguments,
        workspace_id=workspace_id,
    )

    return {
        "decision": "ALLOW",
        "task_id": task_id,
        "tool": tool_name,
        "policy_id": policy_result.policy_id,
        "approval_id": approval_id,
        "result": result,
    }
