import pytest
import httpx
from fastapi.testclient import TestClient
from mcp import Client

from app.mcp_server import MCPServerConfig, create_codedna_mcp_server
from tests.conftest import create_agent_task, create_policy_rule


class FastAPITestClientTransport(httpx.BaseTransport):
    """Bridge httpx.Client requests directly into FastAPI's TestClient."""

    def __init__(self, test_client: TestClient) -> None:
        self._test_client = test_client

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        resp = self._test_client.request(
            method=request.method,
            url=str(request.url.raw_path.decode("ascii")),
            headers=dict(request.headers),
            content=request.content,
        )
        return httpx.Response(
            status_code=resp.status_code,
            headers=resp.headers,
            content=resp.content,
            request=request,
        )


@pytest.mark.asyncio
async def test_mcp_initialization_and_tool_discovery(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])

    # Default config keeps http_fetch disabled
    default_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
        )
    )
    async with Client(default_server) as mcp_client:
        tools_result = await mcp_client.list_tools()
        tool_names = {t.name for t in tools_result.tools}
        assert tool_names == {"list_notes", "create_note", "query_database", "gmail_list_messages", "gmail_get_message"}
        for tool in tools_result.tools:
            props = tool.input_schema.get("properties", {})
            assert "task_id" not in props
            assert "token" not in props

    # enable_http_fetch=True without allowlist STILL keeps http_fetch disabled
    no_allowlist_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
            enable_http_fetch=True,
            http_allowlist=(),
        )
    )
    async with Client(no_allowlist_server) as mcp_client:
        tool_names = {t.name for t in (await mcp_client.list_tools()).tools}
        assert "http_fetch" not in tool_names

    # Explicit enable_http_fetch=True + non-empty allowlist exposes http_fetch
    http_enabled_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
            enable_http_fetch=True,
            http_allowlist=("example.com",),
        )
    )
    async with Client(http_enabled_server) as mcp_client:
        tool_names = {t.name for t in (await mcp_client.list_tools()).tools}
        assert tool_names == {"list_notes", "create_note", "query_database", "gmail_list_messages", "gmail_get_message", "http_fetch"}


@pytest.mark.asyncio
async def test_mcp_authorized_execution_and_http_mode(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read", "notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="ALLOW")
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    # Test via HTTP mode wired into live FastAPI gateway
    mcp_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            gateway_url="http://testserver",
            mode="http",
        ),
        http_transport=FastAPITestClientTransport(client),
    )

    async with Client(mcp_server) as mcp_client:
        create_res = await mcp_client.call_tool("create_note", {"content": "from mcp http"})
        assert create_res.is_error is False
        assert create_res.structured_content is not None
        assert create_res.structured_content["decision"] == "ALLOW"
        assert create_res.structured_content["result"]["note"]["content"] == "from mcp http"

        list_res = await mcp_client.call_tool("list_notes", {})
        assert list_res.is_error is False
        assert list_res.structured_content["result"]["count"] == 1

    # Verify audit logs recorded both MCP tool calls without leaking token
    logs = client.get(f"/audit-logs?task_id={task['task_id']}", headers=admin_headers).json()["logs"]
    assert len(logs) == 2
    assert all(entry["decision"] == "ALLOW" for entry in logs)
    assert task["access_token"] not in str(logs)


@pytest.mark.asyncio
async def test_mcp_missing_scope_revocation_and_deny_policy(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read", "notes:write"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")
    create_policy_rule(client, admin_headers, tool_name="query_database", decision="ALLOW")
    create_policy_rule(
        client,
        admin_headers,
        tool_name="create_note",
        decision="DENY",
        reason="Blocked by MCP deny rule",
        conditions={"argument_contains": {"content": "forbidden"}},
    )
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="ALLOW")

    mcp_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
        )
    )

    async with Client(mcp_server) as mcp_client:
        # 1. Missing scope (db:read)
        no_scope = await mcp_client.call_tool("query_database", {"query": "SELECT * FROM notes"})
        assert no_scope.is_error is True
        assert no_scope.structured_content["status"] == "BLOCKED"
        assert "db:read" in no_scope.structured_content["message"]

        # 2. DENY policy
        denied = await mcp_client.call_tool("create_note", {"content": "this is forbidden"})
        assert denied.is_error is True
        assert denied.structured_content["status"] == "BLOCKED"
        assert "Blocked by MCP deny rule" in denied.structured_content["message"]

        # 3. LLM cannot inject/override task_id in tool arguments; identity stays bound to server config
        spoof_attempt = await mcp_client.call_tool(
            "list_notes",
            {"task_id": "other-agent-id"},
        )
        assert spoof_attempt.is_error is False
        assert spoof_attempt.structured_content["task_id"] == task["task_id"]
        assert spoof_attempt.structured_content["task_id"] != "other-agent-id"

        # 4. Revocation blocks subsequent MCP calls
        assert client.post(f"/tasks/{task['task_id']}/revoke", headers=admin_headers).status_code == 200
        revoked = await mcp_client.call_tool("list_notes", {})
        assert revoked.is_error is True
        assert revoked.structured_content["status"] == "BLOCKED"
        assert "revoked" in revoked.structured_content["message"].lower()


@pytest.mark.asyncio
async def test_mcp_require_approval_workflow(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read", "notes:write"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")
    create_policy_rule(
        client,
        admin_headers,
        tool_name="create_note",
        decision="REQUIRE_APPROVAL",
        reason="Human approval required before writing notes",
    )

    mcp_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
        )
    )

    async with Client(mcp_server) as mcp_client:
        pending = await mcp_client.call_tool("create_note", {"content": "needs signoff"})
        assert pending.is_error is False
        assert pending.structured_content is not None
        assert pending.structured_content["status"] == "PENDING_APPROVAL"
        approval_id = pending.structured_content["approval_id"]
        assert approval_id
        assert "approve" in pending.structured_content["instructions"].lower()

        # Confirm tool did NOT execute prematurely
        notes = await mcp_client.call_tool("list_notes", {})
        assert notes.structured_content["result"]["count"] == 0

        # Admin approves
        approve_resp = client.post(f"/approvals/{approval_id}/approve", headers=admin_headers)
        assert approve_resp.status_code == 200

        # Retry via MCP with approval_id
        approved_exec = await mcp_client.call_tool(
            "create_note",
            {"content": "needs signoff", "approval_id": approval_id},
        )
        assert approved_exec.is_error is False
        assert approved_exec.structured_content["status"] == "ALLOW"
        assert approved_exec.structured_content["result"]["note"]["content"] == "needs signoff"


@pytest.mark.asyncio
async def test_mcp_http_fetch_ssrf_blocked_when_enabled(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["http:fetch"])
    create_policy_rule(client, admin_headers, tool_name="http_fetch", decision="ALLOW")

    mcp_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=task["task_id"],
            token=task["access_token"],
            mode="direct",
            enable_http_fetch=True,
            http_allowlist=("example.com",),
        )
    )

    async with Client(mcp_server) as mcp_client:
        blocked = await mcp_client.call_tool(
            "http_fetch",
            {"url": "http://127.0.0.1:8000/audit-logs"},
        )
        assert blocked.is_error is True
        assert blocked.structured_content["status"] == "BLOCKED"
