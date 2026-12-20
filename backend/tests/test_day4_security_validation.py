import hashlib
import os
import socket
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.database.db import db_session, get_all_notes, get_audit_logs, get_task, init_db
from app.gateway.proxy import create_task_record, execute_tool_request
from app.main import app
from app.policy import PolicyCreate, create_policy
from codedna import CodeDNAAuthenticationError, CodeDNAAuthorizationError, CodeDNAClient
from tests.conftest import ADMIN_KEY, create_agent_task, create_policy_rule


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_day4_scenarios_a_through_h_lifecycle(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # Scenario A — Agent registration
    reg_resp = client.post(
        "/tasks",
        headers=admin_headers,
        json={"name": "research-assistant", "scopes": ["notes:read"]},
    )
    assert reg_resp.status_code == 200
    agent = reg_resp.json()
    assert agent["name"] == "research-assistant"
    assert agent["scopes"] == ["notes:read"]
    raw_token = agent["access_token"]
    assert raw_token

    # Token displayed only once; GET /tasks omits token_hash and access_token
    listed = client.get("/tasks", headers=admin_headers).json()["tasks"]
    assert len(listed) == 1
    assert "access_token" not in listed[0]
    assert "token_hash" not in listed[0]

    # DB stores SHA-256 hash, never plaintext
    db_task = get_task(agent["task_id"])
    assert db_task is not None
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    assert db_task["token_hash"] == expected_hash
    assert db_task["token_hash"] != raw_token

    # Scenario B — Authorized execution
    create_policy_rule(
        client,
        admin_headers,
        name="Allow list_notes",
        task_id=agent["task_id"],
        tool_name="list_notes",
        decision="ALLOW",
        reason="Read access permitted",
    )
    b_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": raw_token},
        json={"task_id": agent["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert b_resp.status_code == 200
    assert b_resp.json()["decision"] == "ALLOW"

    # Scenario C — Scope enforcement
    c_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": raw_token},
        json={
            "task_id": agent["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "should not persist"},
        },
    )
    assert c_resp.status_code == 403
    assert len(get_all_notes()) == 0

    # Scenario D — Default deny (agent has db:read scope, no policy exists)
    db_agent = create_agent_task(client, admin_headers, name="db-agent", scopes=["db:read"])
    d_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": db_agent["access_token"]},
        json={
            "task_id": db_agent["task_id"],
            "tool_name": "query_database",
            "arguments": {"query": "SELECT * FROM notes"},
        },
    )
    assert d_resp.status_code == 403
    assert "default deny" in d_resp.json()["detail"].lower()

    # Scenario E — Explicit DENY overrides ALLOW
    writer = create_agent_task(
        client, admin_headers, name="writer-agent", scopes=["notes:read", "notes:write"]
    )
    create_policy_rule(
        client,
        admin_headers,
        name="Broad allow",
        task_id=writer["task_id"],
        tool_name="create_note",
        decision="ALLOW",
        priority=1,
        reason="Allow note creation",
    )
    create_policy_rule(
        client,
        admin_headers,
        name="Explicit deny secret",
        task_id=writer["task_id"],
        tool_name="create_note",
        decision="DENY",
        priority=999,
        reason="Forbidden secret keyword",
        conditions={"argument_contains": {"content": "secret"}},
    )
    e_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer["access_token"]},
        json={
            "task_id": writer["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "top secret leak"},
        },
    )
    assert e_resp.status_code == 403
    assert "Forbidden secret keyword" in e_resp.json()["detail"]

    # Scenario F — Human approval & replay protection
    create_policy_rule(
        client,
        admin_headers,
        name="Require approval for writer",
        task_id=writer["task_id"],
        tool_name="create_note",
        decision="REQUIRE_APPROVAL",
        reason="Needs human review",
    )
    f_pending = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer["access_token"]},
        json={
            "task_id": writer["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "governed note"},
        },
    )
    assert f_pending.status_code == 202
    approval_id = f_pending.json()["approval_id"]
    assert len(get_all_notes()) == 0

    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 200

    f_exec = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer["access_token"]},
        json={
            "task_id": writer["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "governed note"},
            "approval_id": approval_id,
        },
    )
    assert f_exec.status_code == 200
    assert len(get_all_notes()) == 1

    f_replay = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer["access_token"]},
        json={
            "task_id": writer["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "governed note"},
            "approval_id": approval_id,
        },
    )
    assert f_replay.status_code == 403
    assert len(get_all_notes()) == 1

    # Scenario H — Agent revocation on research-assistant
    rev_resp = client.post(f"/tasks/{agent['task_id']}/revoke", headers=admin_headers)
    assert rev_resp.status_code == 200
    h_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": raw_token},
        json={"task_id": agent["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert h_resp.status_code == 403

    ra_logs = get_audit_logs(task_id=agent["task_id"])
    assert [entry["decision"] for entry in ra_logs] == ["BLOCK", "BLOCK", "ALLOW"]


def test_day4_scenario_g_approval_security_and_concurrency_race(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    writer_a = create_agent_task(
        client, admin_headers, name="race-agent-a", scopes=["notes:read", "notes:write"]
    )
    writer_b = create_agent_task(
        client, admin_headers, name="race-agent-b", scopes=["notes:read", "notes:write"]
    )
    create_policy_rule(
        client,
        admin_headers,
        tool_name="create_note",
        decision="REQUIRE_APPROVAL",
        reason="Approval required",
    )

    # Create and approve request for writer_a
    pending = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer_a["access_token"]},
        json={
            "task_id": writer_a["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "atomic note"},
        },
    )
    assert pending.status_code == 202
    approval_id = pending.json()["approval_id"]
    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 200

    # Cross-agent, cross-tool, modified args all blocked
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": writer_b["access_token"]},
            json={
                "task_id": writer_b["task_id"],
                "tool_name": "create_note",
                "arguments": {"content": "atomic note"},
                "approval_id": approval_id,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": writer_a["access_token"]},
            json={
                "task_id": writer_a["task_id"],
                "tool_name": "list_notes",
                "arguments": {},
                "approval_id": approval_id,
            },
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": writer_a["access_token"]},
            json={
                "task_id": writer_a["task_id"],
                "tool_name": "create_note",
                "arguments": {"content": "tampered note"},
                "approval_id": approval_id,
            },
        ).status_code
        == 403
    )

    # Concurrent race test: 10 threads simultaneously consume the SAME approval_id
    barrier = threading.Barrier(10)

    def attempt_consume() -> str:
        barrier.wait(timeout=5)
        try:
            res = execute_tool_request(
                task_id=writer_a["task_id"],
                token=writer_a["access_token"],
                tool_name="create_note",
                arguments={"content": "atomic note"},
                approval_id=approval_id,
            )
            return res["decision"]
        except PermissionError:
            return "BLOCKED"

    with ThreadPoolExecutor(max_workers=10) as pool:
        outcomes = list(pool.map(lambda _: attempt_consume(), range(10)))

    assert outcomes.count("ALLOW") == 1
    assert outcomes.count("BLOCKED") == 9
    assert len(get_all_notes()) == 1

    # Expired approval blocked
    pending_exp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer_a["access_token"]},
        json={
            "task_id": writer_a["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "expired note"},
        },
    ).json()["approval_id"]
    client.post(f"/approvals/{pending_exp}/approve", headers=admin_headers)
    past = (datetime.now(timezone.utc) - timedelta(minutes=15)).isoformat()
    with db_session() as conn:
        conn.execute("UPDATE approvals SET expires_at = ? WHERE id = ?", (past, pending_exp))
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": writer_a["access_token"]},
            json={
                "task_id": writer_a["task_id"],
                "tool_name": "create_note",
                "arguments": {"content": "expired note"},
                "approval_id": pending_exp,
            },
        ).status_code
        == 403
    )

    # Revoked agent cannot consume an approved request
    pending_rev = client.post(
        "/tools/execute",
        headers={"x-codedna-token": writer_a["access_token"]},
        json={
            "task_id": writer_a["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "revoked note"},
        },
    ).json()["approval_id"]
    client.post(f"/approvals/{pending_rev}/approve", headers=admin_headers)
    client.post(f"/tasks/{writer_a['task_id']}/revoke", headers=admin_headers)
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": writer_a["access_token"]},
            json={
                "task_id": writer_a["task_id"],
                "tool_name": "create_note",
                "arguments": {"content": "revoked note"},
                "approval_id": pending_rev,
            },
        ).status_code
        == 403
    )


def test_day4_sql_hardening_and_blank_input_guards(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    # Blank agent name rejected
    assert (
        client.post(
            "/tasks",
            headers=admin_headers,
            json={"name": "   ", "scopes": ["notes:read"]},
        ).status_code
        == 422
    )

    db_agent = create_agent_task(client, admin_headers, name="sql-sec-agent", scopes=["db:read"])
    create_policy_rule(client, admin_headers, tool_name="query_database", decision="ALLOW")

    # Whitespace token rejected as 401
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": "   "},
            json={"task_id": db_agent["task_id"], "tool_name": "query_database", "arguments": {"query": "SELECT * FROM notes"}},
        ).status_code
        == 401
    )

    # CTE table bypass & dangerous SQLite functions blocked
    blocked_sql = [
        "WITH leaked AS (SELECT * FROM tasks) SELECT * FROM leaked",
        "SELECT randomblob(1000000000) FROM notes",
        "SELECT load_extension('evil.dll') FROM notes",
        "SELECT sqlite_version() FROM notes",
    ]
    for query in blocked_sql:
        resp = client.post(
            "/tools/execute",
            headers={"x-codedna-token": db_agent["access_token"]},
            json={
                "task_id": db_agent["task_id"],
                "tool_name": "query_database",
                "arguments": {"query": query},
            },
        )
        assert resp.status_code == 400, f"Expected 400 for {query}, got {resp.status_code}"


@pytest.mark.asyncio
async def test_day4_mcp_stdio_subprocess_auth_scope_and_revocation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "day4_stdio_mcp.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))

    init_db()
    task = create_task_record("stdio-sec-agent", ["notes:read"])
    create_policy(
        PolicyCreate(
            name="Allow read notes",
            task_id=task["task_id"],
            tool_name="list_notes",
            decision="ALLOW",
            reason="Authorized stdio read",
        )
    )

    backend_root = Path(__file__).resolve().parents[1]
    env = os.environ.copy()
    env.update(
        {
            "CODEDNA_DB_PATH": str(db_path),
            "CODEDNA_MCP_MODE": "direct",
            "CODEDNA_TASK_ID": task["task_id"],
            "CODEDNA_TOKEN": task["access_token"],
            "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false",
            "PYTHONPATH": str(backend_root),
        }
    )

    server_params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "app.mcp_server"],
        env=env,
        cwd=str(backend_root),
    )

    async with stdio_client(server_params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            init_res = await session.initialize()
            assert init_res.server_info.name == "CodeDNA"

            tools_res = await session.list_tools()
            assert {t.name for t in tools_res.tools} == {"list_notes", "create_note", "query_database", "gmail_list_messages", "gmail_get_message"}
            for t in tools_res.tools:
                props = t.input_schema.get("properties", {})
                assert "task_id" not in props
                assert "token" not in props

            # Authorized call succeeds
            ok = await session.call_tool("list_notes", {})
            assert ok.is_error is False

            # Missing scope blocked over real stdio subprocess
            blocked = await session.call_tool("create_note", {"content": "no write scope"})
            assert blocked.is_error is True

            # Revoke task in SQLite while subprocess is running -> immediate rejection
            with db_session() as conn:
                conn.execute("UPDATE tasks SET is_revoked = 1 WHERE task_id = ?", (task["task_id"],))

            revoked = await session.call_tool("list_notes", {})
            assert revoked.is_error is True


def test_day4_live_uvicorn_python_sdk_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "day4_live_sdk.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))
    monkeypatch.setenv("CODEDNA_ADMIN_KEY", ADMIN_KEY)

    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}"
    try:
        # Wait until live Uvicorn TCP server responds on /health
        deadline = time.time() + 10.0
        while time.time() < deadline:
            try:
                import httpx

                r = httpx.get(f"{base_url}/health", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.1)
        else:
            raise AssertionError("Live Uvicorn server failed to start within 10s")

        with CodeDNAClient(base_url=base_url, admin_key=ADMIN_KEY) as admin_sdk:
            agent = admin_sdk.create_task("live-sdk-agent", ["notes:read", "notes:write"])

        # Seed ALLOW for list_notes and REQUIRE_APPROVAL for create_note
        create_policy(
            PolicyCreate(
                name="Live SDK read",
                task_id=agent.task_id,
                tool_name="list_notes",
                decision="ALLOW",
                reason="Live SDK allow",
            )
        )
        create_policy(
            PolicyCreate(
                name="Live SDK write approval",
                task_id=agent.task_id,
                tool_name="create_note",
                decision="REQUIRE_APPROVAL",
                reason="Live SDK approval required",
            )
        )

        with CodeDNAClient(base_url=base_url, token=agent.access_token) as sdk:
            ok = sdk.execute_tool("list_notes", {})
            assert ok.decision == "ALLOW"

            pending = sdk.execute_tool("create_note", {"content": "live sdk pending"})
            assert pending.decision == "PENDING_APPROVAL"
            assert pending.approval_id

            with pytest.raises(CodeDNAAuthorizationError):
                sdk.execute_tool("query_database", {"query": "SELECT * FROM notes"})

            with pytest.raises(CodeDNAAuthenticationError):
                sdk.get_audit_logs()
    finally:
        server.should_exit = True
        thread.join(timeout=5.0)
