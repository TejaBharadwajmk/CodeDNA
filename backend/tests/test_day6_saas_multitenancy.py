from fastapi.testclient import TestClient

from app.auth.service import create_password_reset_token


def _register_and_headers(
    client: TestClient,
    *,
    email: str,
    full_name: str,
    password: str = "StrongPass123!",
    workspace_name: str | None = None,
) -> tuple[dict, dict[str, str]]:
    resp = client.post(
        "/auth/register",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "workspace_name": workspace_name,
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    headers = {
        "x-csrf-token": data["csrf_token"],
        "x-workspace-id": data["active_workspace_id"],
    }
    return data, headers


def test_registration_login_refresh_rotation_and_logout(client: TestClient) -> None:
    reg_data, headers = _register_and_headers(
        client,
        email="alice@acme.io",
        full_name="Alice",
        workspace_name="Acme Security",
    )
    assert reg_data["user"]["email"] == "alice@acme.io"
    assert len(reg_data["workspaces"]) == 1
    assert reg_data["workspaces"][0]["role"] == "OWNER"

    # Duplicate email rejected
    dup = client.post(
        "/auth/register",
        json={"email": "alice@acme.io", "full_name": "Alice 2", "password": "StrongPass123!"},
    )
    assert dup.status_code == 400

    # Invalid login rejected
    bad_login = client.post(
        "/auth/login",
        json={"email": "alice@acme.io", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds
    good_login = client.post(
        "/auth/login",
        json={"email": "alice@acme.io", "password": "StrongPass123!"},
    )
    assert good_login.status_code == 200
    csrf = good_login.json()["csrf_token"]
    old_refresh = client.cookies.get("codedna_refresh")
    assert old_refresh

    # Refresh token rotation
    refreshed = client.post("/auth/refresh", headers={"x-csrf-token": csrf})
    assert refreshed.status_code == 200
    new_csrf = refreshed.json()["csrf_token"]
    new_refresh = client.cookies.get("codedna_refresh")
    assert new_refresh and new_refresh != old_refresh

    # Reusing old refresh token must fail and revoke family
    client.cookies.set("codedna_refresh", old_refresh)
    reuse = client.post("/auth/refresh", headers={"x-csrf-token": new_csrf})
    assert reuse.status_code == 401

    # Logout revokes session
    client.cookies.set("codedna_refresh", new_refresh)
    out = client.post("/auth/logout", headers={"x-csrf-token": new_csrf})
    assert out.status_code == 200
    assert client.get("/auth/me").status_code == 401


def test_password_reset_single_use_flow(client: TestClient) -> None:
    _register_and_headers(client, email="reset@acme.io", full_name="Reset User")

    forgot = client.post("/auth/forgot-password", json={"email": "reset@acme.io"})
    assert forgot.status_code == 200

    raw_token = create_password_reset_token("reset@acme.io")
    assert raw_token is not None

    reset = client.post(
        "/auth/reset-password",
        json={"token": raw_token, "new_password": "NewStrongPassword99!"},
    )
    assert reset.status_code == 200

    # Single-use: second attempt fails
    replay = client.post(
        "/auth/reset-password",
        json={"token": raw_token, "new_password": "AnotherPassword99!"},
    )
    assert replay.status_code == 400

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/auth/login",
            json={"email": "reset@acme.io", "password": "StrongPass123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login",
            json={"email": "reset@acme.io", "password": "NewStrongPassword99!"},
        ).status_code
        == 200
    )


def test_two_tenant_strict_isolation_and_rbac(client: TestClient) -> None:
    # Tenant A registers
    user_a, headers_a = _register_and_headers(
        client, email="owner-a@tenant-a.io", full_name="Owner A", workspace_name="Tenant A"
    )
    ws_a = user_a["active_workspace_id"]

    # Tenant A creates agent, ALLOW policy, REQUIRE_APPROVAL policy
    agent_a = client.post(
        "/tasks",
        headers=headers_a,
        json={"name": "agent-a", "description": "Tenant A agent", "scopes": ["notes:read", "notes:write"]},
    ).json()
    pol_a = client.post(
        "/policies",
        headers=headers_a,
        json={
            "name": "Tenant A Approval",
            "task_id": agent_a["task_id"],
            "tool_name": "create_note",
            "decision": "REQUIRE_APPROVAL",
            "reason": "Tenant A approval",
            "enabled": True,
            "priority": 100,
            "conditions": {},
        },
    ).json()

    # Trigger pending approval for Tenant A
    pending_a = client.post(
        "/tools/execute",
        headers={"x-codedna-token": agent_a["access_token"]},
        json={"task_id": agent_a["task_id"], "tool_name": "create_note", "arguments": {"content": "tenant A note"}},
    )
    assert pending_a.status_code == 202
    approval_a_id = pending_a.json()["approval_id"]

    # Tenant B registers (cookies now belong to Tenant B)
    user_b, headers_b = _register_and_headers(
        client, email="owner-b@tenant-b.io", full_name="Owner B", workspace_name="Tenant B"
    )

    # Tenant B cannot see Tenant A's agents, policies, approvals, or audit logs
    assert client.get("/tasks", headers=headers_b).json()["count"] == 0
    assert client.get(f"/tasks/{agent_a['task_id']}", headers=headers_b).status_code == 404
    assert client.post(f"/tasks/{agent_a['task_id']}/revoke", headers=headers_b).status_code == 404
    assert client.post(f"/tasks/{agent_a['task_id']}/rotate", headers=headers_b).status_code == 404

    assert client.get("/policies", headers=headers_b).json()["count"] == 0
    assert client.get(f"/policies/{pol_a['id']}", headers=headers_b).status_code == 404
    assert client.delete(f"/policies/{pol_a['id']}", headers=headers_b).status_code == 404

    assert client.get("/approvals", headers=headers_b).json()["count"] == 0
    assert client.post(f"/approvals/{approval_a_id}/approve", headers=headers_b).status_code == 404

    assert client.get("/audit-logs", headers=headers_b).json()["count"] == 0

    # Tenant B cannot spoof x-workspace-id to access Tenant A's workspace
    spoof_headers = {"x-csrf-token": headers_b["x-csrf-token"], "x-workspace-id": ws_a}
    assert client.get("/tasks", headers=spoof_headers).status_code == 403

    # RBAC test: Tenant A adds Tenant B as VIEWER -> VIEWER can read but cannot create/revoke/approve
    client.post("/auth/login", json={"email": "owner-a@tenant-a.io", "password": "StrongPass123!"})
    login_a_csrf = client.get("/auth/me").json()["csrf_token"]
    headers_a_fresh = {"x-csrf-token": login_a_csrf, "x-workspace-id": ws_a}

    add_member = client.post(
        f"/workspaces/{ws_a}/members",
        headers=headers_a_fresh,
        json={"email": "owner-b@tenant-b.io", "role": "VIEWER"},
    )
    assert add_member.status_code == 201

    # Log back in as Tenant B and switch to ws_a
    login_b = client.post("/auth/login", json={"email": "owner-b@tenant-b.io", "password": "StrongPass123!"})
    b_csrf = login_b.json()["csrf_token"]
    viewer_headers = {"x-csrf-token": b_csrf, "x-workspace-id": ws_a}

    assert client.get("/tasks", headers=viewer_headers).status_code == 200
    assert (
        client.post(
            "/tasks",
            headers=viewer_headers,
            json={"name": "unauthorized-viewer-agent", "scopes": ["notes:read"]},
        ).status_code
        == 403
    )
    assert client.post(f"/approvals/{approval_a_id}/approve", headers=viewer_headers).status_code == 403
