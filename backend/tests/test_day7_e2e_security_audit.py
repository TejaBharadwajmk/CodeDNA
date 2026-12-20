from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.database.session import get_engine
from tests.test_day6_saas_multitenancy import _register_and_headers


def test_day7_cross_tenant_notes_sql_and_workspace_attacks(client: TestClient) -> None:
    # Customer A registers, creates agent, allows list_notes, create_note, query_database
    user_a, headers_a = _register_and_headers(
        client, email="a@tenant-a.io", full_name="Customer A", workspace_name="Workspace A"
    )
    ws_a = user_a["active_workspace_id"]
    agent_a = client.post(
        "/tasks",
        headers=headers_a,
        json={"name": "agent-a", "scopes": ["notes:read", "notes:write", "db:read"]},
    ).json()
    for tool in ("list_notes", "create_note", "query_database"):
        client.post(
            "/policies",
            headers=headers_a,
            json={
                "name": f"Allow {tool}",
                "task_id": agent_a["task_id"],
                "tool_name": tool,
                "decision": "ALLOW",
                "reason": "Allowed for A",
                "enabled": True,
                "priority": 100,
                "conditions": {},
            },
        )

    # Customer A creates a confidential note
    created_note = client.post(
        "/tools/execute",
        headers={"x-codedna-token": agent_a["access_token"]},
        json={"task_id": agent_a["task_id"], "tool_name": "create_note", "arguments": {"content": "Tenant A secret"}},
    )
    assert created_note.status_code == 200

    # Customer B registers
    user_b, headers_b = _register_and_headers(
        client, email="b@tenant-b.io", full_name="Customer B", workspace_name="Workspace B"
    )
    agent_b = client.post(
        "/tasks",
        headers=headers_b,
        json={"name": "agent-b", "scopes": ["notes:read", "notes:write", "db:read"]},
    ).json()
    for tool in ("list_notes", "query_database"):
        client.post(
            "/policies",
            headers=headers_b,
            json={
                "name": f"Allow {tool}",
                "task_id": agent_b["task_id"],
                "tool_name": tool,
                "decision": "ALLOW",
                "reason": "Allowed for B",
                "enabled": True,
                "priority": 100,
                "conditions": {},
            },
        )

    # Customer B calling list_notes or query_database MUST NOT see Customer A's note
    b_notes = client.post(
        "/tools/execute",
        headers={"x-codedna-token": agent_b["access_token"]},
        json={"task_id": agent_b["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert b_notes.status_code == 200
    assert b_notes.json()["result"]["count"] == 0

    b_sql = client.post(
        "/tools/execute",
        headers={"x-codedna-token": agent_b["access_token"]},
        json={"task_id": agent_b["task_id"], "tool_name": "query_database", "arguments": {"query": "SELECT id, content FROM notes"}},
    )
    assert b_sql.status_code == 200
    assert b_sql.json()["result"]["count"] == 0

    # Customer B cannot access or mutate Customer A's workspace or members
    assert client.patch(f"/workspaces/{ws_a}", headers=headers_b, json={"name": "Hacked"}).status_code == 403
    assert client.request("DELETE", f"/workspaces/{ws_a}", headers=headers_b, json={"confirm_name": "Workspace A"}).status_code == 403
    assert client.get(f"/workspaces/{ws_a}/members", headers=headers_b).status_code == 403
    assert client.post(f"/workspaces/{ws_a}/members", headers=headers_b, json={"email": "b@tenant-b.io", "role": "ADMIN"}).status_code == 403


def test_day7_csrf_protection_cannot_be_bypassed(client: TestClient) -> None:
    user_a, _headers_a = _register_and_headers(
        client, email="csrf@acme.io", full_name="CSRF User", workspace_name="CSRF WS"
    )
    ws_id = user_a["active_workspace_id"]

    # Missing x-csrf-token -> 403
    assert (
        client.post(
            "/tasks",
            headers={"x-workspace-id": ws_id},
            json={"name": "csrf-agent", "scopes": ["notes:read"]},
        ).status_code
        == 403
    )

    # Mismatched x-csrf-token -> 403
    assert (
        client.post(
            "/tasks",
            headers={"x-workspace-id": ws_id, "x-csrf-token": "wrong-csrf-token"},
            json={"name": "csrf-agent", "scopes": ["notes:read"]},
        ).status_code
        == 403
    )


def test_day7_alembic_upgrade_from_0001_preserves_legacy_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "legacy_upgrade.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))
    monkeypatch.delenv("DATABASE_URL", raising=False)

    backend_root = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_root / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_root / "migrations"))

    # Start at Day 5 schema (0001) and insert legacy rows
    command.upgrade(alembic_cfg, "0001_initial_schema")
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO tasks (task_id, name, scopes, token_hash, created_at, is_revoked) "
                "VALUES ('legacy-task-1', 'legacy-agent', '[\"notes:read\"]', 'hash123', '2026-12-17T00:00:00+00:00', 0)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO notes (id, content, created_at) "
                "VALUES ('legacy-note-1', 'legacy note', '2026-12-17T00:00:00+00:00')"
            )
        )

    # Upgrade to Day 6 schema (0002)
    command.upgrade(alembic_cfg, "head")

    with engine.connect() as conn:
        row = conn.execute(text("SELECT task_id, workspace_id FROM tasks WHERE task_id = 'legacy-task-1'")).fetchone()
        assert row is not None
        assert row[0] == "legacy-task-1"
        assert row[1] is None  # Legacy data preserved with NULL workspace_id, never assigned to a customer


def test_day7_blocked_and_allowed_events_visible_in_workspace_audit_logs(client: TestClient) -> None:
    user_a, headers_a = _register_and_headers(
        client, email="audit-a@acme.io", full_name="Audit A", workspace_name="Audit WS A"
    )
    ws_a = user_a["active_workspace_id"]
    agent_a = client.post(
        "/tasks",
        headers=headers_a,
        json={"name": "audit-agent-a", "scopes": ["notes:read"]},
    ).json()
    client.post(
        "/policies",
        headers=headers_a,
        json={
            "name": "Allow list_notes",
            "task_id": agent_a["task_id"],
            "tool_name": "list_notes",
            "decision": "ALLOW",
            "reason": "Allow read",
            "enabled": True,
            "priority": 100,
            "conditions": {},
        },
    )

    # 1. Authorized execution -> ALLOW
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": agent_a["access_token"]},
            json={"task_id": agent_a["task_id"], "tool_name": "list_notes", "arguments": {}},
        ).status_code
        == 200
    )

    # 2. Missing scope execution -> BLOCK
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": agent_a["access_token"]},
            json={"task_id": agent_a["task_id"], "tool_name": "create_note", "arguments": {"content": "blocked write"}},
        ).status_code
        == 403
    )

    # 3. Both ALLOW and BLOCK events appear in Workspace A's /audit-logs with workspace_id == ws_a
    client.post("/auth/login", json={"email": "audit-a@acme.io", "password": "StrongPass123!"})
    logs_a = client.get("/audit-logs").json()["logs"]
    assert len(logs_a) == 2
    assert {l["decision"] for l in logs_a} == {"ALLOW", "BLOCK"}
    assert all(l["workspace_id"] == ws_a for l in logs_a)

    # 4. Second workspace cannot see Workspace A's ALLOW or BLOCK events
    _user_b, headers_b = _register_and_headers(
        client, email="audit-b@acme.io", full_name="Audit B", workspace_name="Audit WS B"
    )
    assert client.get("/audit-logs", headers=headers_b).json()["count"] == 0
