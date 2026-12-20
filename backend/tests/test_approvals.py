from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from app.database.db import db_session
from tests.conftest import create_agent_task, create_policy_rule


def _request_note_approval(client: TestClient, task: dict, content: str = "sensitive action") -> str:
    resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "create_note", "arguments": {"content": content}},
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["decision"] == "PENDING_APPROVAL"
    assert body["status"] == "PENDING"
    assert "approval_id" in body
    return body["approval_id"]


def test_approval_creation_does_not_execute_and_succeeds_after_approve(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:read", "notes:write"])
    create_policy_rule(client, admin_headers, tool_name="list_notes", decision="ALLOW")
    create_policy_rule(
        client,
        admin_headers,
        tool_name="create_note",
        decision="REQUIRE_APPROVAL",
        reason="Human approval required for note writes",
    )

    approval_id = _request_note_approval(client, task, content="approved payload")

    # Tool must NOT have executed yet
    notes_before = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={"task_id": task["task_id"], "tool_name": "list_notes", "arguments": {}},
    ).json()["result"]
    assert notes_before["count"] == 0

    # Retrying with pending approval_id must fail (409)
    pending_retry = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "approved payload"},
            "approval_id": approval_id,
        },
    )
    assert pending_retry.status_code == 409

    # Approve via admin API
    approve_resp = client.post(
        f"/approvals/{approval_id}/approve",
        headers=admin_headers,
        json={"decision_note": "Looks safe"},
    )
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "APPROVED"

    # Repeated decision must be rejected (409)
    repeat_approve = client.post(f"/approvals/{approval_id}/approve", headers=admin_headers)
    assert repeat_approve.status_code == 409

    # Execute with approval_id
    exec_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "approved payload"},
            "approval_id": approval_id,
        },
    )
    assert exec_resp.status_code == 200
    assert exec_resp.json()["decision"] == "ALLOW"
    assert exec_resp.json()["approval_id"] == approval_id
    assert exec_resp.json()["result"]["note"]["content"] == "approved payload"

    # Approval replay must be blocked
    replay_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "approved payload"},
            "approval_id": approval_id,
        },
    )
    assert replay_resp.status_code == 403
    assert "consumed" in replay_resp.json()["detail"].lower()


def test_approval_rejection_blocks_execution(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="REQUIRE_APPROVAL")

    approval_id = _request_note_approval(client, task, content="risky payload")

    reject_resp = client.post(
        f"/approvals/{approval_id}/reject",
        headers=admin_headers,
        json={"decision_note": "Too risky"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "REJECTED"

    # Cannot approve after rejection
    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 409

    exec_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "risky payload"},
            "approval_id": approval_id,
        },
    )
    assert exec_resp.status_code == 403
    assert "rejected" in exec_resp.json()["detail"].lower()


def test_argument_tampering_and_cross_task_replay_blocked(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task_a = create_agent_task(client, admin_headers, name="agent-a", scopes=["notes:write"])
    task_b = create_agent_task(client, admin_headers, name="agent-b", scopes=["notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="REQUIRE_APPROVAL")

    approval_id = _request_note_approval(client, task_a, content="original safe text")
    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 200

    # Tampered arguments
    tampered = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task_a["access_token"]},
        json={
            "task_id": task_a["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "tampered evil text"},
            "approval_id": approval_id,
        },
    )
    assert tampered.status_code == 403
    assert "integrity" in tampered.json()["detail"].lower()

    # Cross-task use
    cross_task = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task_b["access_token"]},
        json={
            "task_id": task_b["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "original safe text"},
            "approval_id": approval_id,
        },
    )
    assert cross_task.status_code == 403


def test_expired_approval_blocked(client: TestClient, admin_headers: dict[str, str]) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="REQUIRE_APPROVAL")

    approval_id = _request_note_approval(client, task, content="time sensitive")
    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 200

    past = (datetime.now(timezone.utc) - timedelta(minutes=11)).isoformat()
    with db_session() as conn:
        conn.execute("UPDATE approvals SET expires_at = ? WHERE id = ?", (past, approval_id))

    exec_resp = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "time sensitive"},
            "approval_id": approval_id,
        },
    )
    assert exec_resp.status_code == 403
    assert "expired" in exec_resp.json()["detail"].lower()


def test_approved_request_revalidates_revocation_and_policy(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    task = create_agent_task(client, admin_headers, scopes=["notes:write"])
    create_policy_rule(client, admin_headers, tool_name="create_note", decision="REQUIRE_APPROVAL")

    approval_id = _request_note_approval(client, task, content="delayed exec")
    assert client.post(f"/approvals/{approval_id}/approve", headers=admin_headers).status_code == 200

    # Add a new DENY policy after human approval -> must still block
    deny_rule = create_policy_rule(
        client,
        admin_headers,
        tool_name="create_note",
        decision="DENY",
        reason="Emergency lockdown",
    )
    denied_after_approve = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "delayed exec"},
            "approval_id": approval_id,
        },
    )
    assert denied_after_approve.status_code == 403

    # Remove lockdown, revoke task -> must still block
    assert client.delete(f"/policies/{deny_rule['id']}", headers=admin_headers).status_code == 200
    assert client.post(f"/tasks/{task['task_id']}/revoke", headers=admin_headers).status_code == 200

    revoked_after_approve = client.post(
        "/tools/execute",
        headers={"x-codedna-token": task["access_token"]},
        json={
            "task_id": task["task_id"],
            "tool_name": "create_note",
            "arguments": {"content": "delayed exec"},
            "approval_id": approval_id,
        },
    )
    assert revoked_after_approve.status_code == 403
