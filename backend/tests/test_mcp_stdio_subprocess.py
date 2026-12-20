import os
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.database.db import get_audit_logs, init_db
from app.gateway.proxy import create_task_record
from app.policy import PolicyCreate, create_policy


@pytest.mark.asyncio
async def test_mcp_stdio_subprocess_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Spawn the real `python -m app.mcp_server` subprocess and exercise stdio MCP transport."""
    db_path = tmp_path / "stdio_mcp_test.db"
    monkeypatch.setenv("CODEDNA_DB_PATH", str(db_path))

    init_db()
    task = create_task_record("stdio-agent", ["notes:read", "notes:write"])
    create_policy(
        PolicyCreate(
            name="Allow stdio read",
            task_id=task["task_id"],
            tool_name="list_notes",
            decision="ALLOW",
            reason="Stdio smoke test allow",
        )
    )
    create_policy(
        PolicyCreate(
            name="Allow stdio write",
            task_id=task["task_id"],
            tool_name="create_note",
            decision="ALLOW",
            reason="Stdio smoke test allow",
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
            init_result = await session.initialize()
            assert init_result.server_info.name == "CodeDNA"

            tools_resp = await session.list_tools()
            assert {t.name for t in tools_resp.tools} == {
                "list_notes",
                "create_note",
                "query_database",
                "gmail_list_messages",
                "gmail_get_message",
            }

            created = await session.call_tool("create_note", {"content": "hello from stdio subprocess"})
            assert created.is_error is False

            listed = await session.call_tool("list_notes", {})
            assert listed.is_error is False

    logs = get_audit_logs(task_id=task["task_id"])
    assert len(logs) == 2
    assert {entry["tool_name"] for entry in logs} == {"create_note", "list_notes"}
    assert all(entry["decision"] == "ALLOW" for entry in logs)
