"""
Repeatable 16-step End-to-End CodeDNA Security Demonstration.

Usage:
  # Isolated mode (default — uses a temporary SQLite database, never touches codedna.db):
  python scripts/e2e_demo.py

  # Live mode (populates a running gateway so you can watch results in the React dashboard):
  python scripts/e2e_demo.py --live http://127.0.0.1:8000 --admin-key <ADMIN_KEY>
"""

import argparse
import os
import sys
import tempfile
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))
SDK_ROOT = BACKEND_ROOT / "sdk"
if str(SDK_ROOT) not in sys.path:
    sys.path.insert(0, str(SDK_ROOT))

from codedna import CodeDNAAuthorizationError, CodeDNAClient  # noqa: E402


class _TestClientTransport(httpx.BaseTransport):
    def __init__(self, tc: TestClient) -> None:
        self._tc = tc

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        resp = self._tc.request(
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


def run_demo(
    base_url: str,
    admin_key: str,
    transport: httpx.BaseTransport | None = None,
) -> None:
    admin_headers = {"x-admin-key": admin_key}

    def raw_post(path: str, json_body: dict | None = None) -> httpx.Response:
        with httpx.Client(base_url=base_url, transport=transport, timeout=10.0) as c:
            return c.post(path, headers=admin_headers, json=json_body)

    print("1. Authenticating admin against /tools...")
    with CodeDNAClient(base_url=base_url, admin_key=admin_key, transport=transport) as admin:
        tools = admin.list_tools()
        print(f"   Authenticated. Registered tools: {[t.name for t in tools]}")

        print("2-3. Registering agent & issuing one-time token...")
        agent = admin.create_task("e2e-demo-agent", ["notes:read", "notes:write"])
        print(f"   Registered task_id={agent.task_id}")

    print("4. Creating ALLOW policy for list_notes...")
    allow_resp = raw_post(
        "/policies",
        {
            "name": "Demo Allow Read Notes",
            "task_id": agent.task_id,
            "tool_name": "list_notes",
            "decision": "ALLOW",
            "priority": 100,
            "reason": "Demo read access allowed",
            "enabled": True,
            "conditions": {},
        },
    )
    allow_resp.raise_for_status()

    with CodeDNAClient(base_url=base_url, token=agent.access_token, task_id=agent.task_id, transport=transport) as sdk:
        print("5. Executing authorized list_notes...")
        read_res = sdk.execute_tool("list_notes", {})
        assert read_res.decision == "ALLOW"
        print(f"   ALLOW -> notes count = {read_res.result['count']}")

        print("6. Creating DENY policy for blocked keyword...")
        deny_resp = raw_post(
            "/policies",
            {
                "name": "Demo Block Secret Notes",
                "task_id": agent.task_id,
                "tool_name": "create_note",
                "decision": "DENY",
                "priority": 10,
                "reason": "Blocked sensitive keyword in note",
                "enabled": True,
                "conditions": {"argument_contains": {"content": "secret"}},
            },
        )
        deny_resp.raise_for_status()

        print("7. Attempting blocked operation...")
        try:
            sdk.execute_tool("create_note", {"content": "leak secret key"})
            raise AssertionError("Expected CodeDNAAuthorizationError")
        except CodeDNAAuthorizationError as exc:
            print(f"   BLOCKED as expected: {exc.message}")

        print("8. Creating REQUIRE_APPROVAL policy for create_note...")
        appr_pol = raw_post(
            "/policies",
            {
                "name": "Demo Require Approval For Note Writes",
                "task_id": agent.task_id,
                "tool_name": "create_note",
                "decision": "REQUIRE_APPROVAL",
                "priority": 50,
                "reason": "Human approval required for note writes",
                "enabled": True,
                "conditions": {},
            },
        )
        appr_pol.raise_for_status()

        print("9. Triggering REQUIRE_APPROVAL -> PENDING_APPROVAL...")
        pending = sdk.execute_tool("create_note", {"content": "approved audit entry"})
        assert pending.decision == "PENDING_APPROVAL"
        assert pending.approval_id
        print(f"   Paused with approval_id={pending.approval_id}")

        print("10. Admin approving request...")
        decided = raw_post(
            f"/approvals/{pending.approval_id}/approve",
            {"decision_note": "Approved during E2E demo"},
        )
        decided.raise_for_status()
        assert decided.json()["status"] == "APPROVED"

        print("11-12. Retrying with approval_id -> executes once...")
        executed = sdk.execute_tool(
            "create_note",
            {"content": "approved audit entry"},
            approval_id=pending.approval_id,
        )
        assert executed.decision == "ALLOW"
        print(f"   Executed note id={executed.result['note']['id']}")

        print("13. Replaying consumed approval_id -> must fail...")
        try:
            sdk.execute_tool(
                "create_note",
                {"content": "approved audit entry"},
                approval_id=pending.approval_id,
            )
            raise AssertionError("Expected replay block")
        except CodeDNAAuthorizationError as exc:
            print(f"   Replay blocked: {exc.message}")

        print("14. Admin revoking agent...")
        rev = raw_post(f"/tasks/{agent.task_id}/revoke")
        rev.raise_for_status()
        assert rev.json()["status"] == "REVOKED"

        print("15. Further execution after revocation -> must fail...")
        try:
            sdk.execute_tool("list_notes", {})
            raise AssertionError("Expected revocation block")
        except CodeDNAAuthorizationError as exc:
            print(f"   Post-revocation blocked: {exc.message}")

    print("16. Verifying full Audit Log trail...")
    with CodeDNAClient(base_url=base_url, admin_key=admin_key, transport=transport) as admin:
        logs = admin.get_audit_logs(task_id=agent.task_id)
        print(f"   Recorded {len(logs)} audit events: {[l.decision for l in logs]}")
        assert len(logs) == 6
        assert {l.decision for l in logs} == {"ALLOW", "BLOCK", "PENDING_APPROVAL"}

    print("E2E Demo completed successfully: all 16 checks verified.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run CodeDNA 16-step E2E demo")
    parser.add_argument("--live", default=None, help="Live gateway base URL (omit for isolated temp DB)")
    parser.add_argument("--admin-key", default=os.getenv("CODEDNA_ADMIN_KEY", ""), help="Admin key for live mode")
    args = parser.parse_args()

    if args.live:
        if not args.admin_key:
            raise SystemExit("Provide --admin-key or CODEDNA_ADMIN_KEY when using --live")
        run_demo(args.live, args.admin_key)
        return

    with tempfile.TemporaryDirectory() as tmp_dir:
        os.environ["CODEDNA_DB_PATH"] = str(Path(tmp_dir) / "e2e_demo.db")
        os.environ["CODEDNA_ADMIN_KEY"] = "e2e-demo-admin-key"
        from app.main import app

        with TestClient(app) as tc:
            run_demo("http://testserver", "e2e-demo-admin-key", transport=_TestClientTransport(tc))


if __name__ == "__main__":
    main()
