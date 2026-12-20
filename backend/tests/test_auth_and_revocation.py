from fastapi.testclient import TestClient

from tests.conftest import create_agent_task, create_policy_rule


def test_task_creation_and_no_token_hash_leak(client: TestClient, admin_headers: dict[str, str]) -> None:
    created = create_agent_task(client, admin_headers, name="alpha-agent", scopes=["notes:read"])
    assert "access_token" in created
    assert created["scopes"] == ["notes:read"]

    list_resp = client.get("/tasks", headers=admin_headers)
    assert list_resp.status_code == 200
    tasks = list_resp.json()["tasks"]
    assert len(tasks) == 1
    assert "token_hash" not in tasks[0]
    assert "access_token" not in tasks[0]

    single_resp = client.get(f"/tasks/{created['task_id']}", headers=admin_headers)
    assert single_resp.status_code == 200
    assert "token_hash" not in single_resp.json()


def test_admin_auth_enforcement(client: TestClient, monkeypatch) -> None:
    assert client.get("/tasks").status_code == 401
    assert client.get("/tasks", headers={"x-admin-key": "wrong"}).status_code == 401
    assert client.get("/policies").status_code == 401
    assert client.get("/approvals").status_code == 401
    assert client.get("/tools").status_code == 401
    assert client.get("/audit-logs").status_code == 401

    monkeypatch.delenv("CODEDNA_ADMIN_KEY", raising=False)
    assert client.get("/tasks", headers={"x-admin-key": "anything"}).status_code == 503


def test_valid_and_invalid_token_execution(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    ok_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["decision"] == "ALLOW"

    bad_token_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": "wrong-token"},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert bad_token_resp.status_code == 401

    unknown_task_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": "non-existent-task", "tool_name": "list_notes", "arguments": {}},
    )
    assert unknown_task_resp.status_code == 401

    missing_header_resp = client.post(
        "/tools/execute",
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert missing_header_resp.status_code == 401


def test_revoked_token_is_rejected_during_execution(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")

    # Succeeds before revocation
    pre_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert pre_resp.status_code == 200

    # Revoke token
    revoke_resp = client.post(f"/tasks/{task['task_id']}/revoke", headers=admin_headers)
    assert revoke_resp.status_code == 200
    assert revoke_resp.json()["status"] == "REVOKED"

    # Must be blocked after revocation
    post_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert post_resp.status_code == 403
    assert "revoked" in post_resp.json()["detail"].lower()

    logs = client.get(f"/audit-logs?task_id={task['task_id']}", headers=admin_headers).json()["logs"]
    assert logs[0]["decision"] == "BLOCK"
    assert "revoked" in logs[0]["reason"].lower()


def test_missing_scope_blocked_even_if_policy_allows(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="ALLOW")

    resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "hello"}},
    )
    assert resp.status_code == 403
    assert "notes:write" in resp.json()["detail"]
