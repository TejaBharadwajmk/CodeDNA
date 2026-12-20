from typing import Any

import sqlglot
from sqlalchemy import text
from sqlglot import exp

from app.database.session import get_engine, is_sqlite_url

ALLOWED_QUERY_TABLES = frozenset({"notes"})
DISALLOWED_SQL_FUNCTIONS = frozenset(
    {
        "load_extension",
        "randomblob",
        "zeroblob",
        "fts3_tokenizer",
        "edit",
        "readfile",
        "writefile",
        "sqlite_version",
        "current_version",
        "sqlite_source_id",
        "sqlite_compileoption_used",
        "sqlite_compileoption_get",
        "pg_sleep",
        "pg_read_file",
        "pg_ls_dir",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "version",
    }
)
MAX_QUERY_LENGTH = 2000
MAX_QUERY_ROWS = 100

_DISALLOWED_EXP_NAMES = (
    "Insert",
    "Update",
    "Delete",
    "Drop",
    "Create",
    "Alter",
    "Command",
    "Pragma",
    "Commit",
    "Rollback",
    "Transaction",
    "Merge",
    "Set",
    "Attach",
    "Detach",
    "TruncateTable",
    "Use",
)

_DISALLOWED_EXP_TYPES = tuple(
    cls for name in _DISALLOWED_EXP_NAMES if (cls := getattr(exp, name, None)) is not None
)


def validate_query_database(arguments: dict[str, Any]) -> str:
    """Validate that query_database receives a single read-only SELECT on allowed tables."""
    if not isinstance(arguments, dict):
        raise ValueError("Arguments must be an object")

    extra_keys = set(arguments.keys()) - {"query"}
    if extra_keys:
        raise ValueError(f"Unsupported arguments for query_database: {sorted(extra_keys)}")

    query = arguments.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ValueError("A non-empty SQL query string is required")

    if len(query) > MAX_QUERY_LENGTH:
        raise ValueError("SQL query exceeds maximum length")

    dialect = "sqlite" if is_sqlite_url() else "postgres"
    try:
        parsed = sqlglot.parse(query, read=dialect)
    except Exception as exc:
        raise ValueError(f"Invalid SQL syntax: {exc}") from exc

    statements = [stmt for stmt in parsed if stmt is not None]
    if len(statements) != 1:
        raise ValueError("Only a single SQL statement is permitted")

    stmt = statements[0]
    if not isinstance(stmt, (exp.Select, exp.Union)):
        raise ValueError("Only read-only SELECT queries are permitted")

    for node in stmt.walk():
        if _DISALLOWED_EXP_TYPES and isinstance(node, _DISALLOWED_EXP_TYPES):
            raise ValueError(f"Disallowed SQL operation: {type(node).__name__}")

        if isinstance(node, exp.Func):
            func_name = (
                node.name if isinstance(node, exp.Anonymous) else node.sql_name()
            ).strip().lower()
            if func_name in DISALLOWED_SQL_FUNCTIONS:
                raise ValueError(f"Disallowed SQL function: {func_name}")

        if isinstance(node, exp.Table):
            if node.db or node.catalog:
                raise ValueError("Cross-database or attached schema queries are not permitted")
            table_name = (node.name or "").strip().lower()
            if table_name not in ALLOWED_QUERY_TABLES:
                raise ValueError(f"Table '{table_name}' is not permitted for querying")

    return stmt.sql(dialect=dialect)


def query_database(
    arguments: dict[str, Any],
    workspace_id: str | None = None,
) -> dict[str, Any]:
    """Execute a validated read-only SQL query against SQLite or PostgreSQL."""
    safe_sql = validate_query_database(arguments)
    if workspace_id is not None:
        dialect = "sqlite" if is_sqlite_url() else "postgres"
        parsed = sqlglot.parse_one(safe_sql, read=dialect)
        if isinstance(parsed, exp.Select):
            parsed = parsed.where(
                exp.EQ(
                    this=exp.column("workspace_id"),
                    expression=exp.Placeholder(this="codedna_ws_id"),
                )
            )
            safe_sql = parsed.sql(dialect=dialect)

    engine = get_engine()
    params = {"codedna_ws_id": workspace_id} if workspace_id is not None else {}

    with engine.connect() as conn:
        if is_sqlite_url():
            conn.execute(text("PRAGMA query_only = ON"))
            try:
                result = conn.execute(text(safe_sql), params)
                rows = result.mappings().fetchmany(MAX_QUERY_ROWS + 1)
            finally:
                conn.execute(text("PRAGMA query_only = OFF"))
        else:
            with conn.begin():
                conn.execute(text("SET TRANSACTION READ ONLY"))
                conn.execute(text("SET LOCAL statement_timeout = '3000ms'"))
                result = conn.execute(text(safe_sql), params)
                rows = result.mappings().fetchmany(MAX_QUERY_ROWS + 1)

        truncated = len(rows) > MAX_QUERY_ROWS
        if truncated:
            rows = rows[:MAX_QUERY_ROWS]

        records = [dict(row) for row in rows]
        return {
            "rows": records,
            "count": len(records),
            "truncated": truncated,
        }
