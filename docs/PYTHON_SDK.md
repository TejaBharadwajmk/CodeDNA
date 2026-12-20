# CodeDNA Python SDK

The `codedna` Python SDK (`backend/sdk/codedna`) wraps the CodeDNA HTTP API using `httpx` and `pydantic` with typed models, structured error classes, timeouts, and context-manager cleanup.

## Installation / Import

Inside the `backend` virtual environment, `codedna` is configured on the Python path (`backend/sdk`). To install it into another environment:

```powershell
pip install --no-build-isolation --no-deps -e backend/sdk
```

## Quick Example (Agent Tool Execution)

```python
from codedna import CodeDNAClient, CodeDNAAuthorizationError

with CodeDNAClient(
    base_url="http://127.0.0.1:8000",
    token="<AGENT_TOKEN>",
    timeout=10.0,
) as client:
    try:
        outcome = client.execute_tool(
            tool_name="list_notes",
            arguments={},
        )
        if outcome.decision == "PENDING_APPROVAL":
            print(f"Paused for approval: {outcome.approval_id}")
        else:
            print("Result:", outcome.result)
    except CodeDNAAuthorizationError as exc:
        print(f"Blocked by Zero-Trust gateway: {exc.message}")
```

## Administrative Operations

Administrative operations (`create_task`, `get_task`, `list_tools`, `get_audit_logs`) require `admin_key` and cannot be called with an ordinary agent `token`:

```python
from codedna import CodeDNAClient

with CodeDNAClient(
    base_url="http://127.0.0.1:8000",
    admin_key="<YOUR_ADMIN_KEY>",
) as admin:
    task = admin.create_task(
        name="research-assistant",
        scopes=["notes:read", "notes:write", "db:read"],
    )
    print("Task ID:", task.task_id)
    # Store task.access_token securely; it is shown only once.

    tools = admin.list_tools()
    logs = admin.get_audit_logs(task_id=task.task_id, limit=20)
```

## Exception Hierarchy

| Exception | HTTP Status / Cause |
| --- | --- |
| `CodeDNAAuthenticationError` | `401` / `503` (invalid/missing token or admin key) |
| `CodeDNAAuthorizationError` | `403` (revoked token, missing scope, policy `DENY`, approval error) |
| `CodeDNAConflictError` | `409` (approval still `PENDING` or already decided) |
| `CodeDNANotFoundError` | `404` (unknown tool, task, policy, or approval) |
| `CodeDNAValidationError` | `400` / `422` (invalid arguments or SQL/URL validation failure) |
| `CodeDNATimeoutError` | Request exceeded configured `timeout` |
| `CodeDNAConnectionError` | Gateway unreachable |
