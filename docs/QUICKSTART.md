# CodeDNA Quickstart

**CodeDNA** is a Zero-Trust security gateway for AI agents. Every agent tool call passes through a centralized 9-step enforcement pipeline: identity lookup, hashed token validation, revocation check, tool & argument validation, scope check, policy evaluation (`DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`), single-use human approval verification, tool execution, and redacted audit logging.

## 1. Start the Gateway

```powershell
cd "c:\Users\Teja\Code DNA\backend"
$env:CODEDNA_ADMIN_KEY = "<YOUR_ADMIN_KEY>"
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Verify health:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
```

## 2. End-to-End Walkthrough (Admin + SDK + Policy + Approval)

```python
import httpx
from codedna import CodeDNAClient

BASE_URL = "http://127.0.0.1:8000"
ADMIN_KEY = "<YOUR_ADMIN_KEY>"

# 1. Admin creates an agent identity and policy rules
with CodeDNAClient(base_url=BASE_URL, admin_key=ADMIN_KEY) as admin:
    task = admin.create_task("demo-agent", ["notes:read", "notes:write"])

# Create ALLOW policy for list_notes and REQUIRE_APPROVAL for create_note
headers = {"x-admin-key": ADMIN_KEY}
httpx.post(f"{BASE_URL}/policies", headers=headers, json={
    "name": "Allow reading notes",
    "task_id": "*",
    "tool_name": "list_notes",
    "decision": "ALLOW",
    "reason": "Safe read operation",
}).raise_for_status()

httpx.post(f"{BASE_URL}/policies", headers=headers, json={
    "name": "Approve note writes",
    "task_id": "*",
    "tool_name": "create_note",
    "decision": "REQUIRE_APPROVAL",
    "reason": "Human sign-off required for writes",
}).raise_for_status()

# 2. Agent attempts write -> paused with PENDING_APPROVAL
with CodeDNAClient(base_url=BASE_URL, token=task.access_token) as agent:
    pending = agent.execute_tool("create_note", {"content": "Zero-Trust verified note"})
    assert pending.decision == "PENDING_APPROVAL"

    # 3. Admin approves the specific request
    httpx.post(f"{BASE_URL}/approvals/{pending.approval_id}/approve", headers=headers).raise_for_status()

    # 4. Agent retries with approval_id -> ALLOW & executes
    executed = agent.execute_tool(
        "create_note",
        {"content": "Zero-Trust verified note"},
        approval_id=pending.approval_id,
    )
    print("Executed:", executed.result)

    # 5. Agent reads notes
    notes = agent.execute_tool("list_notes", {})
    print("Notes:", notes.result)
```

## 3. Run Automated Tests

All tests run against isolated temporary SQLite databases (`tmp_path`) without modifying `backend/codedna.db`:

```powershell
cd "c:\Users\Teja\Code DNA\backend"
.\venv\Scripts\python.exe -m compileall app sdk
.\venv\Scripts\python.exe -m pytest -q
```
