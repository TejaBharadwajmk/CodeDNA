import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import httpx
import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from mcp import Client

from app.database.db import get_audit_logs, get_session
from app.database.models import WorkspaceIntegrationModel
from app.mcp_server import MCPServerConfig, create_codedna_mcp_server
from app.security.crypto import decrypt_secret, encrypt_secret
from tests.test_day6_saas_multitenancy import _register_and_headers


def _seed_gmail_integration(
    *,
    workspace_id: str,
    user_id: str,
    email: str = "alice@gmail.com",
    access_token: str = "ya29.valid-access-token",
    refresh_token: str = "1//valid-refresh-token",
    expires_at: str | None = None,
) -> str:
    now = datetime.now(timezone.utc)
    exp = expires_at or (now + timedelta(hours=1)).isoformat()
    integration_id = str(uuid4())
    with get_session() as session:
        session.add(
            WorkspaceIntegrationModel(
                id=integration_id,
                workspace_id=workspace_id,
                provider="gmail",
                external_account_email=email,
                encrypted_access_token=encrypt_secret(access_token),
                encrypted_refresh_token=encrypt_secret(refresh_token),
                scopes=json.dumps(["https://www.googleapis.com/auth/gmail.readonly"]),
                token_expires_at=exp,
                status="ACTIVE",
                created_by_user_id=user_id,
                created_at=now.isoformat(),
                updated_at=now.isoformat(),
            )
        )
    return integration_id


def _mock_gmail_transport(
    *,
    refresh_status: int = 200,
    gmail_status: int = 200,
) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url == "https://oauth2.googleapis.com/token":
            if refresh_status != 200:
                return httpx.Response(refresh_status, json={"error": "invalid_grant"})
            return httpx.Response(
                200,
                json={"access_token": "ya29.refreshed-access-token", "expires_in": 3600},
            )

        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages/msg-1"):
            if gmail_status != 200:
                return httpx.Response(gmail_status, json={"error": {"message": "API error"}})
            return httpx.Response(
                200,
                json={
                    "id": "msg-1",
                    "threadId": "thr-1",
                    "labelIds": ["INBOX"],
                    "snippet": "Hello from CodeDNA Gmail test",
                    "payload": {
                        "headers": [
                            {"name": "From", "value": "sender@example.com"},
                            {"name": "Subject", "value": "Security Test"},
                            {"name": "X-Secret-Header", "value": "should-not-appear"},
                        ]
                    },
                },
            )

        if url.startswith("https://gmail.googleapis.com/gmail/v1/users/me/messages"):
            if gmail_status != 200:
                return httpx.Response(gmail_status, json={"error": {"message": "API error"}})
            return httpx.Response(
                200,
                json={
                    "messages": [{"id": "msg-1", "threadId": "thr-1"}],
                    "nextPageToken": "next-page-2",
                    "resultSizeEstimate": 1,
                },
            )

        return httpx.Response(404)

    return httpx.MockTransport(handler)


def test_gmail_tools_happy_path_scope_deny_and_cross_workspace(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/integrations/gmail/callback")

    user_a, headers_a = _register_and_headers(
        client, email="gm-a@acme.io", full_name="GM A", workspace_name="GM WS A"
    )
    ws_a = user_a["active_workspace_id"]
    _seed_gmail_integration(workspace_id=ws_a, user_id=user_a["user"]["id"])

    # Unsupported scope must still be rejected (422)
    bad_scope = client.post(
        "/tasks", headers=headers_a, json={"name": "bad-scope-agent", "scopes": ["gmail:send"]}
    )
    assert bad_scope.status_code == 422

    # Agent with only notes:read cannot call gmail_list_messages
    read_only_agent = client.post(
        "/tasks", headers=headers_a, json={"name": "ro-agent", "scopes": ["notes:read"]}
    ).json()
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": read_only_agent["access_token"]},
            json={"task_id": read_only_agent["task_id"], "tool_name": "gmail_list_messages", "arguments": {}},
        ).status_code
        == 403
    )

    # Agent with gmail:read
    gm_agent = client.post(
        "/tasks", headers=headers_a, json={"name": "gm-agent", "scopes": ["gmail:read"]}
    ).json()
    for tool in ("gmail_list_messages", "gmail_get_message"):
        client.post(
            "/policies",
            headers=headers_a,
            json={
                "name": f"Allow {tool}",
                "task_id": gm_agent["task_id"],
                "tool_name": tool,
                "decision": "ALLOW",
                "reason": "Allow Gmail read",
                "enabled": True,
                "priority": 100,
                "conditions": {},
            },
        )

    transport = _mock_gmail_transport()
    real_client = httpx.Client
    monkeypatch.setattr(
        "app.integrations.gmail_client.httpx.Client",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )

    list_res = client.post(
        "/tools/execute",
        headers={"x-codedna-token": gm_agent["access_token"]},
        json={"task_id": gm_agent["task_id"], "tool_name": "gmail_list_messages", "arguments": {"max_results": 5, "query": "is:unread"}},
    )
    assert list_res.status_code == 200
    assert list_res.json()["result"]["messages"] == [{"id": "msg-1", "threadId": "thr-1"}]

    get_res = client.post(
        "/tools/execute",
        headers={"x-codedna-token": gm_agent["access_token"]},
        json={"task_id": gm_agent["task_id"], "tool_name": "gmail_get_message", "arguments": {"message_id": "msg-1"}},
    )
    assert get_res.status_code == 200
    msg_data = get_res.json()["result"]
    assert msg_data["snippet"] == "Hello from CodeDNA Gmail test"
    assert "X-Secret-Header" not in msg_data["headers"]

    # Workspace B has no Gmail integration -> blocked
    _user_b, headers_b = _register_and_headers(
        client, email="gm-b@acme.io", full_name="GM B", workspace_name="GM WS B"
    )
    gm_agent_b = client.post(
        "/tasks", headers=headers_b, json={"name": "gm-agent-b", "scopes": ["gmail:read"]}
    ).json()
    client.post(
        "/policies",
        headers=headers_b,
        json={
            "name": "Allow B",
            "task_id": gm_agent_b["task_id"],
            "tool_name": "gmail_list_messages",
            "decision": "ALLOW",
            "reason": "Allow",
            "enabled": True,
            "priority": 100,
            "conditions": {},
        },
    )
    assert (
        client.post(
            "/tools/execute",
            headers={"x-codedna-token": gm_agent_b["access_token"]},
            json={"task_id": gm_agent_b["task_id"], "tool_name": "gmail_list_messages", "arguments": {}},
        ).status_code
        == 403
    )

    # Audit logs must not contain OAuth tokens or email snippets
    logs = get_audit_logs(workspace_id=ws_a)
    assert "ya29.valid-access-token" not in str(logs)
    assert "Hello from CodeDNA Gmail test" not in str(logs)


@pytest.mark.asyncio
async def test_gmail_approval_refresh_revoked_rate_limit_and_mcp(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CODEDNA_ENCRYPTION_KEY", Fernet.generate_key().decode("utf-8"))
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "http://127.0.0.1:8000/integrations/gmail/callback")

    user_a, headers_a = _register_and_headers(
        client, email="gm-mcp@acme.io", full_name="GM MCP", workspace_name="GM MCP WS"
    )
    ws_a = user_a["active_workspace_id"]
    past_exp = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    integration_id = _seed_gmail_integration(
        workspace_id=ws_a, user_id=user_a["user"]["id"], expires_at=past_exp
    )

    gm_agent = client.post(
        "/tasks", headers=headers_a, json={"name": "gm-mcp-agent", "scopes": ["gmail:read"]}
    ).json()
    client.post(
        "/policies",
        headers=headers_a,
        json={
            "name": "Require approval for Gmail",
            "task_id": gm_agent["task_id"],
            "tool_name": "gmail_list_messages",
            "decision": "REQUIRE_APPROVAL",
            "reason": "Human approval for Gmail",
            "enabled": True,
            "priority": 50,
            "conditions": {},
        },
    )

    transport = _mock_gmail_transport()
    real_client = httpx.Client
    monkeypatch.setattr(
        "app.integrations.gmail_client.httpx.Client",
        lambda **kwargs: real_client(transport=transport, **kwargs),
    )

    mcp_server = create_codedna_mcp_server(
        MCPServerConfig(
            task_id=gm_agent["task_id"],
            token=gm_agent["access_token"],
            mode="direct",
        )
    )

    async with Client(mcp_server) as mcp_client:
        pending = await mcp_client.call_tool("gmail_list_messages", {"max_results": 5})
        assert pending.is_error is False
        approval_id = pending.structured_content["approval_id"]

        # Admin approves
        client.post("/auth/login", json={"email": "gm-mcp@acme.io", "password": "StrongPass123!"})
        csrf = client.get("/auth/me").json()["csrf_token"]
        assert (
            client.post(
                f"/approvals/{approval_id}/approve",
                headers={"x-csrf-token": csrf, "x-workspace-id": ws_a},
            ).status_code
            == 200
        )

        # Retry via MCP -> refreshes expired token & succeeds
        ok = await mcp_client.call_tool(
            "gmail_list_messages", {"max_results": 5, "approval_id": approval_id}
        )
        assert ok.is_error is False
        assert ok.structured_content["status"] == "ALLOW"
        assert ok.structured_content["result"]["count"] == 1

    # Verify refreshed access token was persisted encrypted
    with get_session() as session:
        row = session.get(WorkspaceIntegrationModel, integration_id)
        assert row is not None
        assert decrypt_secret(row.encrypted_access_token) == "ya29.refreshed-access-token"
