import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.database.db import db_session
from app.database.models import TaskModel
from app.mcp_server.remote import get_remote_mcp_context, remote_mcp_asgi
from tests.test_day6_saas_multitenancy import _register_and_headers
from tests.test_gmail_phase3 import _mock_gmail_transport, _seed_gmail_integration


def _mcp_headers(token: str | None = None, *, use_x_header: bool = False) -> dict[str, str]:
    headers = {
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
        "Host": "127.0.0.1:8000",
    }
    if token is not None:
        if use_x_header:
            headers["x-codedna-token"] = token
        else:
            headers["Authorization"] = f"Bearer {token}"
    return headers


def _mcp_call(client, token: str | None, tool_name: str, arguments: dict | None = None, *, use_x_header: bool = False):
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": tool_name,
            "arguments": arguments or {},
        },
    }
    return client.post("/mcp/", headers=_mcp_headers(token, use_x_header=use_x_header), json=payload)


def _extract_tool_payload(resp) -> dict:
    body = resp.json()
    if "result" in body:
        result = body["result"]
        if isinstance(result, dict) and "structuredContent" in result and result["structuredContent"] is not None:
            return result["structuredContent"]
        content = result.get("content", [])
        if content and isinstance(content[0], dict) and "text" in content[0]:
            return json.loads(content[0]["text"])
    return body


def _create_workspace_agent(client, headers: dict[str, str], name: str, scopes: list[str]) -> tuple[str, str]:
    resp = client.post("/tasks", headers=headers, json={"name": name, "scopes": scopes})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["task_id"], data["access_token"]


def _create_policy(
    client,
    headers: dict[str, str],
    *,
    name: str,
    task_id: str,
    tool_name: str,
    decision: str,
) -> dict:
    resp = client.post(
        "/policies",
        headers=headers,
        json={
            "name": name,
            "task_id": task_id,
            "tool_name": tool_name,
            "decision": decision,
            "enabled": True,
            "priority": 100,
            "reason": f"Test policy {decision}",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_remote_mcp_rejects_missing_and_invalid_tokens(client):
    missing_resp = _mcp_call(client, None, "list_notes", {})
    assert missing_resp.status_code == 401
    assert missing_resp.json()["detail"] == "Missing agent credentials"

    invalid_resp = _mcp_call(client, "invalid-token-value", "list_notes", {})
    assert invalid_resp.status_code == 401
    assert invalid_resp.json()["detail"] == "Invalid task credentials"


def test_remote_mcp_rejects_revoked_and_expired_tokens(client):
    _, ws_headers = _register_and_headers(
        client,
        email="remote-revoked@example.com",
        full_name="Remote Revoked",
        workspace_name="Revoked WS",
    )
    task_id, token = _create_workspace_agent(client, ws_headers, "revoked-agent", ["notes:read"])

    revoke_resp = client.post(f"/tasks/{task_id}/revoke", headers=ws_headers)
    assert revoke_resp.status_code == 200, revoke_resp.text

    revoked_call = _mcp_call(client, token, "list_notes", {})
    assert revoked_call.status_code == 403
    assert "revoked" in revoked_call.json()["detail"].lower()

    task2_id, token2 = _create_workspace_agent(client, ws_headers, "expired-agent", ["notes:read"])
    with db_session() as conn:
        conn.execute(
            "UPDATE tasks SET expires_at = ? WHERE task_id = ?",
            ((datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat(), task2_id),
        )
        conn.commit()

    expired_call = _mcp_call(client, token2, "list_notes", {}, use_x_header=True)
    assert expired_call.status_code == 401
    assert "expired" in expired_call.json()["detail"].lower()


def test_remote_mcp_concurrent_multi_workspace_isolation(client):
    _, ws_a_headers = _register_and_headers(
        client,
        email="remote-a@example.com",
        full_name="Remote A",
        workspace_name="Workspace A",
    )
    task_a, token_a = _create_workspace_agent(client, ws_a_headers, "agent-a", ["notes:read", "notes:write"])
    _create_policy(client, ws_a_headers, name="allow-a-read", task_id=task_a, tool_name="list_notes", decision="ALLOW")
    _create_policy(client, ws_a_headers, name="allow-a-write", task_id=task_a, tool_name="create_note", decision="ALLOW")

    _, ws_b_headers = _register_and_headers(
        client,
        email="remote-b@example.com",
        full_name="Remote B",
        workspace_name="Workspace B",
    )
    task_b, token_b = _create_workspace_agent(client, ws_b_headers, "agent-b", ["notes:read", "notes:write"])
    _create_policy(client, ws_b_headers, name="allow-b-read", task_id=task_b, tool_name="list_notes", decision="ALLOW")
    _create_policy(client, ws_b_headers, name="allow-b-write", task_id=task_b, tool_name="create_note", decision="ALLOW")

    create_a = _mcp_call(client, token_a, "create_note", {"content": "Secret note for workspace A"})
    assert create_a.status_code == 200, create_a.text
    assert _extract_tool_payload(create_a)["status"] == "ALLOW"

    create_b = _mcp_call(client, token_b, "create_note", {"content": "Secret note for workspace B"})
    assert create_b.status_code == 200, create_b.text
    assert _extract_tool_payload(create_b)["status"] == "ALLOW"

    async def _run_concurrent_reads():
        loop = asyncio.get_running_loop()
        fut_a = loop.run_in_executor(None, lambda: _mcp_call(client, token_a, "list_notes", {}))
        fut_b = loop.run_in_executor(None, lambda: _mcp_call(client, token_b, "list_notes", {}))
        return await asyncio.gather(fut_a, fut_b)

    resp_a, resp_b = asyncio.run(_run_concurrent_reads())
    assert resp_a.status_code == 200
    assert resp_b.status_code == 200

    notes_a = [n["content"] for n in _extract_tool_payload(resp_a)["result"]["notes"]]
    notes_b = [n["content"] for n in _extract_tool_payload(resp_b)["result"]["notes"]]
    assert "Secret note for workspace A" in notes_a
    assert "Secret note for workspace B" not in notes_a
    assert "Secret note for workspace B" in notes_b
    assert "Secret note for workspace A" not in notes_b


def test_remote_mcp_scope_policy_approval_and_replay_protection(client):
    _, ws_headers = _register_and_headers(
        client,
        email="remote-policy@example.com",
        full_name="Remote Policy",
        workspace_name="Policy WS",
    )
    task_id, token = _create_workspace_agent(client, ws_headers, "policy-agent", ["notes:read"])

    # Missing scope -> BLOCKED
    missing_scope = _mcp_call(client, token, "create_note", {"content": "Should be blocked"})
    assert missing_scope.status_code == 200, missing_scope.text
    missing_payload = _extract_tool_payload(missing_scope)
    assert missing_payload["status"] == "BLOCKED"
    assert "notes:write" in missing_payload["message"]

    # ALLOW policy -> ALLOWED
    allow_policy = _create_policy(
        client,
        ws_headers,
        name="allow-list-notes",
        task_id=task_id,
        tool_name="list_notes",
        decision="ALLOW",
    )
    allowed_resp = _mcp_call(client, token, "list_notes", {})
    assert allowed_resp.status_code == 200, allowed_resp.text
    assert _extract_tool_payload(allowed_resp)["status"] == "ALLOW"

    # Switch to REQUIRE_APPROVAL -> PENDING_APPROVAL -> approve -> ALLOWED -> replay BLOCKED
    patch_resp = client.patch(
        f"/policies/{allow_policy['id']}",
        headers=ws_headers,
        json={"decision": "REQUIRE_APPROVAL"},
    )
    assert patch_resp.status_code == 200, patch_resp.text

    pending_resp = _mcp_call(client, token, "list_notes", {})
    assert pending_resp.status_code == 200, pending_resp.text
    pending_payload = _extract_tool_payload(pending_resp)
    assert pending_payload["status"] == "PENDING_APPROVAL"
    approval_id = pending_payload["approval_id"]

    approve_resp = client.post(f"/approvals/{approval_id}/approve", headers=ws_headers)
    assert approve_resp.status_code == 200, approve_resp.text

    approved_resp = _mcp_call(client, token, "list_notes", {"approval_id": approval_id})
    assert approved_resp.status_code == 200, approved_resp.text
    assert _extract_tool_payload(approved_resp)["status"] == "ALLOW"

    replay_resp = _mcp_call(client, token, "list_notes", {"approval_id": approval_id})
    assert replay_resp.status_code == 200, replay_resp.text
    replay_payload = _extract_tool_payload(replay_resp)
    assert replay_payload["status"] == "BLOCKED"
    assert "already been consumed" in replay_payload["message"].lower()


def test_remote_mcp_gmail_list_messages_mocked(client, monkeypatch):
    user, ws_headers = _register_and_headers(
        client,
        email="remote-gmail@example.com",
        full_name="Remote Gmail",
        workspace_name="Gmail WS",
    )
    ws_id = ws_headers["x-workspace-id"]
    _seed_gmail_integration(workspace_id=ws_id, user_id=user["user"]["id"])

    task_id, token = _create_workspace_agent(client, ws_headers, "gmail-agent", ["gmail:read"])
    _create_policy(
        client,
        ws_headers,
        name="allow-gmail-list",
        task_id=task_id,
        tool_name="gmail_list_messages",
        decision="ALLOW",
    )

    import httpx

    orig_client = httpx.Client
    transport = _mock_gmail_transport()
    monkeypatch.setattr("app.integrations.gmail_client.httpx.Client", lambda **kwargs: orig_client(transport=transport, **kwargs))

    resp = _mcp_call(client, token, "gmail_list_messages", {"max_results": 2})
    assert resp.status_code == 200, resp.text
    payload = _extract_tool_payload(resp)
    assert payload["status"] == "ALLOW"
    assert payload["result"]["count"] == 1
    assert payload["result"]["messages"][0]["id"] == "msg-1"


def test_remote_mcp_contextvar_reset_after_exception(client):
    _, ws_headers = _register_and_headers(
        client,
        email="remote-ctx@example.com",
        full_name="Remote Ctx",
        workspace_name="Ctx WS",
    )
    _, token = _create_workspace_agent(client, ws_headers, "ctx-agent", ["notes:read"])

    async def _failing_app(scope, receive, send):
        assert get_remote_mcp_context() is not None
        raise RuntimeError("simulated downstream failure")

    middleware = remote_mcp_asgi.__class__(_failing_app)

    async def _invoke():
        scope = {
            "type": "http",
            "method": "POST",
            "path": "/mcp",
            "headers": [(b"authorization", f"Bearer {token}".encode("utf-8"))],
        }

        async def _receive():
            return {"type": "http.request", "body": b"{}", "more_body": False}

        async def _send(_message):
            return None

        with pytest.raises(RuntimeError, match="simulated downstream failure"):
            await middleware(scope, _receive, _send)

    asyncio.run(_invoke())
    assert get_remote_mcp_context() is None
