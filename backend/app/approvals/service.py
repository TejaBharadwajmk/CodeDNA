import hmac
import json
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import desc, select, text, update

from app.approvals.models import ApprovalRecord
from app.database.models import ApprovalModel
from app.database.session import get_session, is_sqlite_url
from app.security.auth import hash_arguments, redact_arguments

APPROVAL_TTL_MINUTES = 10


class ApprovalNotFoundError(KeyError):
    """Raised when an approval ID does not exist."""


class ApprovalConflictError(ValueError):
    """Raised when an approval state transition conflicts with current status."""


class ApprovalSecurityError(PermissionError):
    """Raised when approval integrity, binding, or expiration check fails."""


def _now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _model_to_record(row: ApprovalModel) -> ApprovalRecord:
    raw_preview = row.arguments_preview
    preview: dict[str, Any]
    try:
        parsed = json.loads(raw_preview) if raw_preview else {}
        preview = parsed if isinstance(parsed, dict) else {"value": parsed}
    except json.JSONDecodeError:
        preview = {}

    return ApprovalRecord(
        id=row.id,
        workspace_id=row.workspace_id,
        task_id=row.task_id,
        tool_name=row.tool_name,
        arguments_hash=row.arguments_hash,
        arguments_preview=preview,
        policy_id=row.policy_id,
        reason=row.reason,
        status=row.status,  # type: ignore[arg-type]
        created_at=row.created_at,
        expires_at=row.expires_at,
        decided_at=row.decided_at,
        decided_by=row.decided_by,
        decision_note=row.decision_note,
        used_at=row.used_at,
    )


def expire_stale_approvals(now: datetime | None = None) -> int:
    """Mark unused PENDING or APPROVED approvals whose expires_at has passed as EXPIRED."""
    cutoff = (now or _now_utc()).isoformat()
    with get_session() as session:
        result = session.execute(
            update(ApprovalModel)
            .where(ApprovalModel.status.in_(("PENDING", "APPROVED")))
            .where(ApprovalModel.expires_at <= cutoff)
            .values(status="EXPIRED")
        )
        return int(result.rowcount or 0)


def create_approval_request(
    task_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    policy_id: str | None,
    reason: str,
    ttl_minutes: int = APPROVAL_TTL_MINUTES,
    workspace_id: str | None = None,
) -> ApprovalRecord:
    """Create a pending approval bound to workspace_id, task_id, tool_name, and canonical args hash."""
    approval_id = str(uuid4())
    now = _now_utc()
    expires_at = now + timedelta(minutes=ttl_minutes)
    args_hash = hash_arguments(arguments)
    args_preview = json.dumps(redact_arguments(arguments), ensure_ascii=False)

    model = ApprovalModel(
        id=approval_id,
        workspace_id=workspace_id,
        task_id=task_id,
        tool_name=tool_name,
        arguments_hash=args_hash,
        arguments_preview=args_preview,
        policy_id=policy_id,
        reason=reason,
        status="PENDING",
        created_at=now.isoformat(),
        expires_at=expires_at.isoformat(),
    )
    with get_session() as session:
        session.add(model)
        session.flush()
        return _model_to_record(model)


def get_approval(approval_id: str, workspace_id: str | None = None) -> ApprovalRecord | None:
    expire_stale_approvals()
    with get_session() as session:
        stmt = select(ApprovalModel).where(ApprovalModel.id == approval_id)
        if workspace_id is not None:
            stmt = stmt.where(ApprovalModel.workspace_id == workspace_id)
        row = session.execute(stmt).scalar_one_or_none()
        return _model_to_record(row) if row is not None else None


def list_approvals(
    status: str | None = None,
    task_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
    workspace_id: str | None = None,
) -> list[ApprovalRecord]:
    expire_stale_approvals()

    stmt = select(ApprovalModel)
    if workspace_id is not None:
        stmt = stmt.where(ApprovalModel.workspace_id == workspace_id)
    if status:
        stmt = stmt.where(ApprovalModel.status == status)
    if task_id:
        stmt = stmt.where(ApprovalModel.task_id == task_id)
    stmt = stmt.order_by(desc(ApprovalModel.created_at)).limit(limit).offset(offset)

    with get_session() as session:
        rows = session.execute(stmt).scalars().all()
        return [_model_to_record(row) for row in rows]


def list_pending_approvals(limit: int = 100) -> list[ApprovalRecord]:
    return list_approvals(status="PENDING", limit=limit)


def _fetch_locked_approval(session, approval_id: str) -> ApprovalModel | None:
    if is_sqlite_url():
        session.execute(text("BEGIN IMMEDIATE"))
        return session.get(ApprovalModel, approval_id)
    return (
        session.execute(
            select(ApprovalModel)
            .where(ApprovalModel.id == approval_id)
            .with_for_update()
        )
        .scalar_one_or_none()
    )


def decide_approval(
    approval_id: str,
    approve: bool,
    decided_by: str = "admin",
    decision_note: str | None = None,
    workspace_id: str | None = None,
) -> ApprovalRecord:
    """Approve or reject a PENDING approval once, rejecting repeated or expired decisions."""
    now_iso = _now_utc().isoformat()
    target_status = "APPROVED" if approve else "REJECTED"

    with get_session() as session:
        row = _fetch_locked_approval(session, approval_id)
        if row is None or (workspace_id is not None and row.workspace_id != workspace_id):
            raise ApprovalNotFoundError(f"Unknown approval request: {approval_id}")

        if row.status == "PENDING" and row.expires_at <= now_iso:
            row.status = "EXPIRED"
            session.commit()
            raise ApprovalConflictError("Approval request has expired")

        if row.status != "PENDING":
            raise ApprovalConflictError(
                f"Approval request is already {row.status} and cannot be decided again"
            )

        result = session.execute(
            update(ApprovalModel)
            .where(ApprovalModel.id == approval_id)
            .where(ApprovalModel.status == "PENDING")
            .values(
                status=target_status,
                decided_at=now_iso,
                decided_by=decided_by,
                decision_note=decision_note,
            )
        )
        if (result.rowcount or 0) != 1:
            raise ApprovalConflictError("Approval decision conflicted with concurrent update")

        session.expire(row)
        updated = session.get(ApprovalModel, approval_id)
        assert updated is not None
        return _model_to_record(updated)


def verify_and_consume_approval(
    approval_id: str,
    task_id: str,
    tool_name: str,
    arguments: dict[str, Any],
) -> ApprovalRecord:
    """
    Validate binding, status, expiration, and atomically consume an APPROVED request.

    Uses `BEGIN IMMEDIATE` on SQLite and `SELECT ... FOR UPDATE` on PostgreSQL
    plus a conditional `WHERE status = 'APPROVED'` update to guarantee single-use
    consumption under concurrency.
    """
    now_iso = _now_utc().isoformat()
    supplied_hash = hash_arguments(arguments)

    with get_session() as session:
        row = _fetch_locked_approval(session, approval_id)
        if row is None:
            raise ApprovalSecurityError("Unknown approval request")

        if row.task_id != task_id:
            raise ApprovalSecurityError("Approval does not belong to this task identity")

        if row.tool_name != tool_name:
            raise ApprovalSecurityError("Approval tool mismatch")

        if not hmac.compare_digest(row.arguments_hash, supplied_hash):
            raise ApprovalSecurityError("Approval argument integrity check failed")

        status = row.status
        if status in ("PENDING", "APPROVED") and row.expires_at <= now_iso:
            row.status = "EXPIRED"
            session.commit()
            raise ApprovalSecurityError("Approval request has expired")

        if status == "EXPIRED":
            raise ApprovalSecurityError("Approval request has expired")

        if status == "REJECTED":
            raise ApprovalSecurityError("Approval request was rejected")

        if status == "CONSUMED":
            raise ApprovalSecurityError("Approval request has already been consumed")

        if status == "PENDING":
            raise ApprovalConflictError("Approval request is still pending human review")

        if status != "APPROVED":
            raise ApprovalSecurityError(f"Approval cannot be used in state: {status}")

        result = session.execute(
            update(ApprovalModel)
            .where(ApprovalModel.id == approval_id)
            .where(ApprovalModel.status == "APPROVED")
            .values(status="CONSUMED", used_at=now_iso)
        )
        if (result.rowcount or 0) != 1:
            raise ApprovalSecurityError("Approval request could not be consumed")

        session.expire(row)
        consumed = session.get(ApprovalModel, approval_id)
        assert consumed is not None
        return _model_to_record(consumed)
