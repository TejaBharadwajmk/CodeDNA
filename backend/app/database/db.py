import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from sqlalchemy import desc, inspect, or_, select, text

from app.database.models import (
    AuditLogModel,
    Base,
    NoteModel,
    TaskModel,
)
from app.database.session import (
    DEFAULT_DB_PATH,
    check_database_health,
    dispose_all_engines,
    get_database_url,
    get_db_path,
    get_engine,
    get_session,
    is_sqlite_url,
)

GENESIS_AUDIT_HASH = "0" * 64


def get_connection() -> sqlite3.Connection:
    """
    Legacy SQLite connection helper retained for backward compatibility in local tests.
    Production code should use `get_session()` (SQLAlchemy).
    """
    db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=5.0, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    """Legacy SQLite context manager retained for existing test helpers."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _ensure_column(engine, table_name: str, column_name: str, column_ddl: str) -> None:
    inspector = inspect(engine)
    if not inspector.has_table(table_name):
        return
    existing_cols = {col["name"] for col in inspector.get_columns(table_name)}
    if column_name not in existing_cols:
        with engine.begin() as conn:
            conn.execute(text(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_ddl}"))


def init_db() -> None:
    """
    Initialize and non-destructively migrate database schema for SQLite or PostgreSQL.

    If `alembic_version` already exists, Alembic manages the schema and `create_all()`
    is skipped so new models are not created outside Alembic migrations.
    """
    engine = get_engine()
    if not inspect(engine).has_table("alembic_version"):
        Base.metadata.create_all(bind=engine)

    # Non-destructive column additions for pre-existing local SQLite databases
    _ensure_column(engine, "tasks", "workspace_id", "VARCHAR(128)")
    _ensure_column(engine, "tasks", "description", "VARCHAR(500)")
    _ensure_column(engine, "tasks", "is_revoked", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(engine, "tasks", "expires_at", "VARCHAR(64)")
    _ensure_column(engine, "tasks", "rotated_at", "VARCHAR(64)")
    _ensure_column(engine, "tasks", "last_used_at", "VARCHAR(64)")
    _ensure_column(engine, "tasks", "execution_count", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(engine, "notes", "workspace_id", "VARCHAR(128)")
    _ensure_column(engine, "policies", "workspace_id", "VARCHAR(128)")
    _ensure_column(engine, "approvals", "workspace_id", "VARCHAR(128)")
    _ensure_column(engine, "audit_logs", "workspace_id", "VARCHAR(128)")
    _ensure_column(engine, "audit_logs", "policy_id", "VARCHAR(128)")
    _ensure_column(engine, "audit_logs", "approval_id", "VARCHAR(128)")
    _ensure_column(engine, "audit_logs", "arguments_preview", "TEXT")
    _ensure_column(engine, "audit_logs", "prev_hash", "VARCHAR(128)")
    _ensure_column(engine, "audit_logs", "event_hash", "VARCHAR(128)")


def compute_audit_event_hash(
    *,
    prev_hash: str,
    task_id: str | None,
    tool_name: str,
    decision: str,
    reason: str,
    policy_id: str | None,
    approval_id: str | None,
    arguments_preview: str | None,
    created_at: str,
) -> str:
    """Compute canonical SHA-256 hash linking an audit record to its predecessor."""
    canonical = json.dumps(
        {
            "prev_hash": prev_hash,
            "task_id": task_id,
            "tool_name": tool_name,
            "decision": decision,
            "reason": reason,
            "policy_id": policy_id,
            "approval_id": approval_id,
            "arguments_preview": arguments_preview,
            "created_at": created_at,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def save_task(
    task_id: str,
    name: str,
    scopes: list[str],
    token_hash: str,
    expires_at: str | None = None,
    workspace_id: str | None = None,
    description: str | None = None,
) -> None:
    with get_session() as session:
        session.add(
            TaskModel(
                task_id=task_id,
                workspace_id=workspace_id,
                name=name,
                description=description,
                scopes=json.dumps(scopes),
                token_hash=token_hash,
                created_at=datetime.now(timezone.utc).isoformat(),
                is_revoked=0,
                expires_at=expires_at,
            )
        )


def _task_model_to_internal(row: TaskModel) -> dict[str, Any]:
    return {
        "task_id": row.task_id,
        "workspace_id": row.workspace_id,
        "name": row.name,
        "description": row.description,
        "scopes": set(json.loads(row.scopes)),
        "token_hash": row.token_hash,
        "created_at": row.created_at,
        "is_revoked": bool(row.is_revoked),
        "expires_at": row.expires_at,
        "rotated_at": row.rotated_at,
        "last_used_at": row.last_used_at,
        "execution_count": int(row.execution_count or 0),
    }


def _task_model_to_public(row: TaskModel) -> dict[str, Any]:
    return {
        "task_id": row.task_id,
        "workspace_id": row.workspace_id,
        "name": row.name,
        "description": row.description,
        "scopes": json.loads(row.scopes),
        "created_at": row.created_at,
        "is_revoked": bool(row.is_revoked),
        "expires_at": row.expires_at,
        "rotated_at": row.rotated_at,
        "last_used_at": row.last_used_at,
        "execution_count": int(row.execution_count or 0),
    }


def record_task_usage(task_id: str) -> None:
    """Update last_used_at and increment execution_count on authenticated gateway activity."""
    with get_session() as session:
        row = session.get(TaskModel, task_id)
        if row is not None:
            row.last_used_at = datetime.now(timezone.utc).isoformat()
            row.execution_count = int(row.execution_count or 0) + 1


def get_task(task_id: str) -> dict[str, Any] | None:
    """Internal task lookup including token_hash for gateway verification."""
    with get_session() as session:
        row = session.get(TaskModel, task_id)
        return _task_model_to_internal(row) if row is not None else None


def get_task_by_token_hash(token_hash: str) -> dict[str, Any] | None:
    """Internal task lookup by SHA-256 token hash when task_id is omitted."""
    with get_session() as session:
        row = session.execute(
            select(TaskModel).where(TaskModel.token_hash == token_hash)
        ).scalar_one_or_none()
        return _task_model_to_internal(row) if row is not None else None


def get_task_public(task_id: str, workspace_id: str | None = None) -> dict[str, Any] | None:
    """Public/admin task representation without token_hash, optionally scoped to workspace_id."""
    with get_session() as session:
        stmt = select(TaskModel).where(TaskModel.task_id == task_id)
        if workspace_id is not None:
            stmt = stmt.where(TaskModel.workspace_id == workspace_id)
        row = session.execute(stmt).scalar_one_or_none()
        return _task_model_to_public(row) if row is not None else None


def list_tasks(
    limit: int = 100,
    offset: int = 0,
    workspace_id: str | None = None,
) -> list[dict[str, Any]]:
    """List tasks with pagination without exposing token_hash."""
    with get_session() as session:
        stmt = select(TaskModel)
        if workspace_id is not None:
            stmt = stmt.where(TaskModel.workspace_id == workspace_id)
        rows = (
            session.execute(
                stmt.order_by(desc(TaskModel.created_at)).limit(limit).offset(offset)
            )
            .scalars()
            .all()
        )
        return [_task_model_to_public(row) for row in rows]


def update_task_token_hash(
    task_id: str,
    new_token_hash: str,
    expires_at: str | None = None,
) -> bool:
    """Atomically rotate an active task's token hash."""
    with get_session() as session:
        row = session.get(TaskModel, task_id)
        if row is None or bool(row.is_revoked):
            return False
        row.token_hash = new_token_hash
        row.rotated_at = datetime.now(timezone.utc).isoformat()
        if expires_at is not None:
            row.expires_at = expires_at
        return True


def revoke_task(task_id: str) -> bool:
    with get_session() as session:
        row = session.get(TaskModel, task_id)
        if row is None:
            return False
        row.is_revoked = 1
        return True


def save_note(note: dict[str, Any], workspace_id: str | None = None) -> None:
    with get_session() as session:
        session.add(
            NoteModel(
                id=note["id"],
                workspace_id=workspace_id,
                content=note["content"],
                created_at=note["created_at"],
            )
        )


def get_all_notes(
    workspace_id: str | None = None,
    filter_workspace: bool = False,
) -> list[dict[str, Any]]:
    with get_session() as session:
        stmt = select(NoteModel)
        if filter_workspace:
            if workspace_id is None:
                stmt = stmt.where(NoteModel.workspace_id.is_(None))
            else:
                stmt = stmt.where(NoteModel.workspace_id == workspace_id)
        elif workspace_id is not None:
            stmt = stmt.where(NoteModel.workspace_id == workspace_id)
        rows = (
            session.execute(stmt.order_by(NoteModel.created_at))
            .scalars()
            .all()
        )
        return [
            {"id": row.id, "content": row.content, "created_at": row.created_at}
            for row in rows
        ]


def save_audit_log(
    task_id: str | None,
    tool_name: str,
    decision: str,
    reason: str,
    policy_id: str | None = None,
    approval_id: str | None = None,
    arguments_preview: str | None = None,
    workspace_id: str | None = None,
) -> None:
    """Append an audit log entry linked into the SHA-256 tamper-evident hash chain."""
    created_at = datetime.now(timezone.utc).isoformat()
    with get_session() as session:
        if is_sqlite_url():
            session.execute(text("BEGIN IMMEDIATE"))
            last = session.execute(
                select(AuditLogModel).order_by(desc(AuditLogModel.id)).limit(1)
            ).scalar_one_or_none()
        else:
            # Serialize audit chain tail appends on PostgreSQL via advisory xact lock
            session.execute(text("SELECT pg_advisory_xact_lock(73918264)"))
            last = session.execute(
                select(AuditLogModel).order_by(desc(AuditLogModel.id)).limit(1)
            ).scalar_one_or_none()

        prev_hash = (last.event_hash if last and last.event_hash else GENESIS_AUDIT_HASH)
        event_hash = compute_audit_event_hash(
            prev_hash=prev_hash,
            task_id=task_id,
            tool_name=tool_name,
            decision=decision,
            reason=reason,
            policy_id=policy_id,
            approval_id=approval_id,
            arguments_preview=arguments_preview,
            created_at=created_at,
        )

        session.add(
            AuditLogModel(
                workspace_id=workspace_id,
                task_id=task_id,
                tool_name=tool_name,
                decision=decision,
                reason=reason,
                policy_id=policy_id,
                approval_id=approval_id,
                arguments_preview=arguments_preview,
                prev_hash=prev_hash,
                event_hash=event_hash,
                created_at=created_at,
            )
        )


def verify_audit_chain() -> dict[str, Any]:
    """
    Verify integrity of the audit log SHA-256 hash chain.

    Detects modified fields, broken links, or deleted intermediate chained rows.
    """
    with get_session() as session:
        rows = (
            session.execute(select(AuditLogModel).order_by(AuditLogModel.id.asc()))
            .scalars()
            .all()
        )

    chained_rows = [r for r in rows if r.event_hash is not None]
    if not chained_rows:
        return {
            "valid": True,
            "total_records": len(rows),
            "chained_records": 0,
            "broken_event_id": None,
            "detail": "No chained audit records present",
        }

    expected_prev = GENESIS_AUDIT_HASH
    for row in chained_rows:
        if row.prev_hash != expected_prev:
            return {
                "valid": False,
                "total_records": len(rows),
                "chained_records": len(chained_rows),
                "broken_event_id": row.id,
                "detail": f"Chain link mismatch at audit event {row.id}",
            }
        recomputed = compute_audit_event_hash(
            prev_hash=row.prev_hash or GENESIS_AUDIT_HASH,
            task_id=row.task_id,
            tool_name=row.tool_name,
            decision=row.decision,
            reason=row.reason,
            policy_id=row.policy_id,
            approval_id=row.approval_id,
            arguments_preview=row.arguments_preview,
            created_at=row.created_at,
        )
        if recomputed != row.event_hash:
            return {
                "valid": False,
                "total_records": len(rows),
                "chained_records": len(chained_rows),
                "broken_event_id": row.id,
                "detail": f"Event hash tamper detected at audit event {row.id}",
            }
        expected_prev = row.event_hash

    return {
        "valid": True,
        "total_records": len(rows),
        "chained_records": len(chained_rows),
        "broken_event_id": None,
        "head_hash": expected_prev,
        "detail": "Audit hash chain verified",
    }


def get_audit_logs(
    limit: int = 100,
    offset: int = 0,
    task_id: str | None = None,
    decision: str | None = None,
    tool_name: str | None = None,
    search: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    workspace_id: str | None = None,
) -> list[dict[str, Any]]:
    stmt = select(AuditLogModel)

    if workspace_id is not None:
        stmt = stmt.where(AuditLogModel.workspace_id == workspace_id)
    if task_id:
        stmt = stmt.where(AuditLogModel.task_id == task_id)
    if decision:
        stmt = stmt.where(AuditLogModel.decision == decision)
    if tool_name:
        stmt = stmt.where(AuditLogModel.tool_name == tool_name)
    if search:
        like_term = f"%{search}%"
        stmt = stmt.where(
            or_(
                AuditLogModel.task_id.ilike(like_term),
                AuditLogModel.tool_name.ilike(like_term),
                AuditLogModel.reason.ilike(like_term),
                AuditLogModel.policy_id.ilike(like_term),
                AuditLogModel.approval_id.ilike(like_term),
            )
        )
    if date_from:
        stmt = stmt.where(AuditLogModel.created_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditLogModel.created_at <= date_to)

    stmt = stmt.order_by(desc(AuditLogModel.id)).limit(limit).offset(offset)

    with get_session() as session:
        rows = session.execute(stmt).scalars().all()

    results: list[dict[str, Any]] = []
    for row in rows:
        preview: Any = row.arguments_preview
        if isinstance(preview, str) and preview:
            try:
                preview = json.loads(preview)
            except json.JSONDecodeError:
                pass
        results.append(
            {
                "id": row.id,
                "workspace_id": row.workspace_id,
                "task_id": row.task_id,
                "tool_name": row.tool_name,
                "decision": row.decision,
                "reason": row.reason,
                "policy_id": row.policy_id,
                "approval_id": row.approval_id,
                "arguments_preview": preview,
                "prev_hash": row.prev_hash,
                "event_hash": row.event_hash,
                "created_at": row.created_at,
            }
        )
    return results


__all__ = [
    "DEFAULT_DB_PATH",
    "GENESIS_AUDIT_HASH",
    "check_database_health",
    "compute_audit_event_hash",
    "db_session",
    "dispose_all_engines",
    "get_all_notes",
    "get_audit_logs",
    "get_connection",
    "get_database_url",
    "get_db_path",
    "get_engine",
    "get_session",
    "get_task",
    "get_task_by_token_hash",
    "get_task_public",
    "init_db",
    "is_sqlite_url",
    "list_tasks",
    "revoke_task",
    "save_audit_log",
    "save_note",
    "save_task",
    "update_task_token_hash",
    "verify_audit_chain",
]
