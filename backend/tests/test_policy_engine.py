from fastapi.testclient import TestClient

from tests.conftest import create_agent_task, create_policy_rule


def test_default_deny_when_no_policy_matches(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read"])

    resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    )
    assert resp.status_code == 403
    assert "default deny" in resp.json()["detail"].lower()


def test_policy_allow_and_deny_and_disable(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read", "notes:write"])
    allow_policy = create_policy_rule(
        client,
        admin_headers,
        name="Allow create_note",
        tool_name="create_note",
        decision="ALLOW",
    )

    resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "safe note"}},
    )
    assert resp.status_code == 200
    assert resp.json()["policy_id"] == allow_policy["id"]

    # Add conditional DENY for secret keyword
    create_policy_rule(
        client,
        admin_headers,
        name="Block sensitive notes",
        tool_name="create_note",
        decision="DENY",
        reason="Sensitive keyword blocked",
        conditions={"argument_contains": {"content": "classified"}},
    )

    blocked = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "this is CLASSIFIED"}},
    )
    assert blocked.status_code == 403
    assert "Sensitive keyword blocked" in blocked.json()["detail"]

    # Disabling ALLOW policy restores default deny
    patch_resp = client.patch(
        f"/policies/{allow_policy['id']}",
        headers=admin_headers,
        json={"enabled": False},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["enabled"] is False

    default_denied = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "safe note"}},
    )
    assert default_denied.status_code == 403


def test_policy_precedence_deny_over_approval_over_allow(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write"])

    # Create ALLOW with highest priority number (lowest number = 1)
    create_policy_rule(
        client,
        admin_headers,
        name="Permissive allow",
        tool_name="create_note",
        decision="ALLOW",
        priority=1,
        reason="Allow all",
    )
    # REQUIRE_APPROVAL with priority 50 must beat ALLOW
    create_policy_rule(
        client,
        admin_headers,
        name="Require approval for deploy",
        tool_name="create_note",
        decision="REQUIRE_APPROVAL",
        priority=50,
        reason="Needs human sign-off",
        conditions={"argument_contains": {"content": "deploy"}},
    )
    # DENY with priority 500 must still beat REQUIRE_APPROVAL and ALLOW
    create_policy_rule(
        client,
        admin_headers,
        name="Deny production deploy",
        tool_name="create_note",
        decision="DENY",
        priority=500,
        reason="Production deploy forbidden",
        conditions={"argument_contains": {"content": "prod"}},
    )

    # Matches ALLOW + REQUIRE_APPROVAL -> REQUIRE_APPROVAL wins
    approval_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "deploy staging"}},
    )
    assert approval_resp.status_code == 202
    assert approval_resp.json()["decision"] == "PENDING_APPROVAL"

    # Matches ALLOW + REQUIRE_APPROVAL + DENY -> DENY wins
    deny_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": "deploy prod"}},
    )
    assert deny_resp.status_code == 403
    assert "Production deploy forbidden" in deny_resp.json()["detail"]


def test_invalid_policy_regex_rejected(client: TestClient, admin_headers: dict[str, str]) -> None:
    resp = client.post(
        "/policies",
        headers=admin_headers,
        json={
            "name": "Bad regex",
            "task_id": "*",
            "tool_name": "create_note",
            "decision": "DENY",
            "reason": "Broken",
            "conditions": {"argument_regex": {"content": "[unclosed"}},
        },
    )
    assert resp.status_code == 422
