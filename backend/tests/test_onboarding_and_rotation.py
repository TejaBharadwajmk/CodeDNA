import httpx
import pytest
from fastapi.testclient import TestClient

from codedna import CodeDNAAuthenticationError, CodeDNAClient
from tests.test_day6_saas_multitenancy import _register_and_headers
from tests.test_mcp_integration import FastAPITestClientTransport


def test_sdk_whitespace_trimming_empty_rejection_and_test_connection(client: TestClient) -> None:
    # Empty or whitespace token rejected immediately
    with pytest.raises(CodeDNAAuthenticationError):
        CodeDNAClient(base_url="http://testserver", token="   \n")

    user, headers = _register_and_headers(
        client, email="sdk-ux@acme.io", full_name="SDK UX", workspace_name="SDK UX WS"
    )
    agent = client.post(
        "/tasks",
        headers=headers,
        json={"name": "ux-agent", "scopes": ["notes:read"]},
    ).json()

    transport = FastAPITestClientTransport(client)

    # 1. Default deny when no policy exists
    with CodeDNAClient(
        base_url="http://testserver ",
        token=f"  {agent['access_token']}\n",
        task_id=agent["task_id"],
        transport=transport,
    ) as sdk:
        assert sdk.test_connection("list_notes")["status"] == "DEFAULT_DENY"

        # 2. Missing scope
        assert sdk.test_connection("create_note", {"content": "probe"})["status"] == "MISSING_SCOPE"

        # 3. Allow list_notes -> CONNECTED + updates last_used_at / execution_count
        client.post(
            "/policies",
            headers=headers,
            json={
                "name": "Allow list_notes",
                "task_id": agent["task_id"],
                "tool_name": "list_notes",
                "decision": "ALLOW",
                "reason": "Allow read",
                "enabled": True,
                "priority": 100,
                "conditions": {},
            },
        )
        assert sdk.test_connection("list_notes")["status"] == "CONNECTED"

    # Verify telemetry updated
    task_info = client.get(f"/tasks/{agent['task_id']}", headers=headers).json()
    assert task_info["last_used_at"] is not None
    assert task_info["execution_count"] == 1

    # 4. Invalid credentials
    with CodeDNAClient(
        base_url="http://testserver",
        token="invalid-short-token",
        task_id=agent["task_id"],
        transport=transport,
    ) as bad_sdk:
        res = bad_sdk.test_connection("list_notes")
        assert res["status"] == "INVALID_CREDENTIALS"
        assert "43-character" in res["detail"]

    # 5. Gateway unavailable
    def offline_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("offline", request=request)

    with CodeDNAClient(
        base_url="http://testserver",
        token=agent["access_token"],
        transport=httpx.MockTransport(offline_handler),
    ) as offline_sdk:
        assert offline_sdk.test_connection("list_notes")["status"] == "GATEWAY_UNAVAILABLE"


def test_token_rotation_rbac_and_cross_tenant_isolation(client: TestClient) -> None:
    user_a, headers_a = _register_and_headers(
        client, email="owner-rot@acme.io", full_name="Owner", workspace_name="Rot WS"
    )
    ws_a = user_a["active_workspace_id"]
    agent_a = client.post(
        "/tasks",
        headers=headers_a,
        json={"name": "rot-agent", "scopes": ["notes:read"]},
    ).json()

    # Register a second user and add as DEVELOPER to ws_a
    _user_dev, headers_dev = _register_and_headers(
        client, email="dev-rot@acme.io", full_name="Dev", workspace_name="Dev WS"
    )

    # Cross-tenant rotation by Dev on ws_a's agent -> 404
    assert client.post(f"/tasks/{agent_a['task_id']}/rotate", headers=headers_dev).status_code == 404

    # Owner adds Dev to ws_a as DEVELOPER
    client.post("/auth/login", json={"email": "owner-rot@acme.io", "password": "StrongPass123!"})
    owner_csrf = client.get("/auth/me").json()["csrf_token"]
    assert (
        client.post(
            f"/workspaces/{ws_a}/members",
            headers={"x-csrf-token": owner_csrf, "x-workspace-id": ws_a},
            json={"email": "dev-rot@acme.io", "role": "DEVELOPER"},
        ).status_code
        == 201
    )

    # DEVELOPER cannot rotate credentials (403)
    client.post("/auth/login", json={"email": "dev-rot@acme.io", "password": "StrongPass123!"})
    dev_csrf = client.get("/auth/me").json()["csrf_token"]
    assert (
        client.post(
            f"/tasks/{agent_a['task_id']}/rotate",
            headers={"x-csrf-token": dev_csrf, "x-workspace-id": ws_a},
        ).status_code
        == 403
    )

    # OWNER can rotate credentials (200)
    client.post("/auth/login", json={"email": "owner-rot@acme.io", "password": "StrongPass123!"})
    owner_csrf = client.get("/auth/me").json()["csrf_token"]
    rot = client.post(
        f"/tasks/{agent_a['task_id']}/rotate",
        headers={"x-csrf-token": owner_csrf, "x-workspace-id": ws_a},
    )
    assert rot.status_code == 200
    assert len(rot.json()["access_token"]) == 43
    assert rot.json()["access_token"] != agent_a["access_token"]
