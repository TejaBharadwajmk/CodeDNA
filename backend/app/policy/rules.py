import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse
from uuid import uuid4

from sqlalchemy import select

from app.database.models import PolicyModel
from app.database.session import get_session
from app.policy.models import PolicyConditions, PolicyCreate, PolicyRecord, PolicyUpdate


def _model_to_policy(row: PolicyModel) -> PolicyRecord:
    raw_conditions = json.loads(row.conditions) if row.conditions else {}
    return PolicyRecord(
        id=row.id,
        workspace_id=row.workspace_id,
        name=row.name,
        task_id=row.task_id,
        tool_name=row.tool_name,
        decision=row.decision,  # type: ignore[arg-type]
        enabled=bool(row.enabled),
        priority=int(row.priority),
        reason=row.reason,
        conditions=PolicyConditions.model_validate(raw_conditions),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def create_policy(payload: PolicyCreate, workspace_id: str | None = None) -> PolicyRecord:
    policy_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    conditions_json = payload.conditions.model_dump_json()

    model = PolicyModel(
        id=policy_id,
        workspace_id=workspace_id,
        name=payload.name,
        task_id=payload.task_id,
        tool_name=payload.tool_name,
        decision=payload.decision,
        enabled=1 if payload.enabled else 0,
        priority=payload.priority,
        reason=payload.reason,
        conditions=conditions_json,
        created_at=now,
        updated_at=now,
    )
    with get_session() as session:
        session.add(model)
        session.flush()
        return _model_to_policy(model)


def get_policy(policy_id: str, workspace_id: str | None = None) -> PolicyRecord | None:
    with get_session() as session:
        stmt = select(PolicyModel).where(PolicyModel.id == policy_id)
        if workspace_id is not None:
            stmt = stmt.where(PolicyModel.workspace_id == workspace_id)
        row = session.execute(stmt).scalar_one_or_none()
        return _model_to_policy(row) if row is not None else None


def list_policies(
    enabled_only: bool = False,
    limit: int | None = None,
    offset: int = 0,
    workspace_id: str | None = None,
    filter_workspace: bool = False,
) -> list[PolicyRecord]:
    stmt = select(PolicyModel)
    if filter_workspace:
        if workspace_id is None:
            stmt = stmt.where(PolicyModel.workspace_id.is_(None))
        else:
            stmt = stmt.where(PolicyModel.workspace_id == workspace_id)
    elif workspace_id is not None:
        stmt = stmt.where(PolicyModel.workspace_id == workspace_id)
    if enabled_only:
        stmt = stmt.where(PolicyModel.enabled == 1)
    stmt = stmt.order_by(
        PolicyModel.priority.asc(),
        PolicyModel.created_at.asc(),
        PolicyModel.id.asc(),
    )
    if limit is not None:
        stmt = stmt.limit(limit).offset(offset)

    with get_session() as session:
        rows = session.execute(stmt).scalars().all()
        return [_model_to_policy(row) for row in rows]


def update_policy(
    policy_id: str,
    payload: PolicyUpdate,
    workspace_id: str | None = None,
) -> PolicyRecord | None:
    updates = payload.model_dump(exclude_unset=True)
    with get_session() as session:
        stmt = select(PolicyModel).where(PolicyModel.id == policy_id)
        if workspace_id is not None:
            stmt = stmt.where(PolicyModel.workspace_id == workspace_id)
        row = session.execute(stmt).scalar_one_or_none()
        if row is None:
            return None
        if not updates:
            return _model_to_policy(row)

        if "name" in updates and updates["name"] is not None:
            row.name = updates["name"]
        if "task_id" in updates and updates["task_id"] is not None:
            row.task_id = updates["task_id"]
        if "tool_name" in updates and updates["tool_name"] is not None:
            row.tool_name = updates["tool_name"]
        if "decision" in updates and updates["decision"] is not None:
            row.decision = updates["decision"]
        if "enabled" in updates and updates["enabled"] is not None:
            row.enabled = 1 if updates["enabled"] else 0
        if "priority" in updates and updates["priority"] is not None:
            row.priority = updates["priority"]
        if "reason" in updates and updates["reason"] is not None:
            row.reason = updates["reason"]
        if payload.conditions is not None:
            row.conditions = payload.conditions.model_dump_json()

        row.updated_at = datetime.now(timezone.utc).isoformat()
        session.flush()
        return _model_to_policy(row)


def delete_policy(policy_id: str, workspace_id: str | None = None) -> bool:
    with get_session() as session:
        stmt = select(PolicyModel).where(PolicyModel.id == policy_id)
        if workspace_id is not None:
            stmt = stmt.where(PolicyModel.workspace_id == workspace_id)
        row = session.execute(stmt).scalar_one_or_none()
        if row is None:
            return False
        session.delete(row)
        return True


def _extract_hostname(arguments: dict[str, Any]) -> str | None:
    url = arguments.get("url")
    if isinstance(url, str) and url.strip():
        parsed = urlparse(url.strip())
        if parsed.hostname:
            return parsed.hostname.lower().rstrip(".")
    domain = arguments.get("domain")
    if isinstance(domain, str) and domain.strip():
        return domain.strip().lower().rstrip(".")
    return None


def _domain_matches(hostname: str, pattern: str) -> bool:
    norm = pattern.strip().lower().rstrip(".")
    if not norm:
        return False
    if norm.startswith("*."):
        suffix = norm[2:]
        return hostname == suffix or hostname.endswith("." + suffix)
    return hostname == norm or hostname.endswith("." + norm)


def matches_conditions(conditions: PolicyConditions, arguments: dict[str, Any]) -> bool:
    """Return True if all configured argument conditions match the request arguments."""
    for key, expected in conditions.argument_equals.items():
        if key not in arguments or arguments[key] != expected:
            return False

    for key, substring in conditions.argument_contains.items():
        val = arguments.get(key)
        if not isinstance(val, str) or substring.lower() not in val.lower():
            return False

    for key, pattern in conditions.argument_regex.items():
        val = arguments.get(key)
        if not isinstance(val, str) or re.search(pattern, val, re.IGNORECASE) is None:
            return False

    for key, limit in conditions.max_length.items():
        val = arguments.get(key)
        if not isinstance(val, str) or len(val) > limit:
            return False

    if conditions.allowed_domains:
        hostname = _extract_hostname(arguments)
        if not hostname or not any(_domain_matches(hostname, dom) for dom in conditions.allowed_domains):
            return False

    if conditions.blocked_domains:
        hostname = _extract_hostname(arguments)
        if not hostname or not any(_domain_matches(hostname, dom) for dom in conditions.blocked_domains):
            return False

    return True
