# CodeDNA MCP Integration

CodeDNA exposes its Zero-Trust AI Agent Security Gateway over the **Model Context Protocol (MCP)** via `app.mcp_server`. Every MCP tool call is authenticated using operator-configured agent credentials and routed strictly through the CodeDNA security pipeline (`execute_tool_request` in direct mode, or `POST /tools/execute` in HTTP mode)—never directly to underlying tool handlers.

## Security Guarantees

- **Operator-bound identity:** `CODEDNA_TOKEN` (and optional `CODEDNA_TASK_ID`) are configured by the server operator in environment variables. LLM-controlled tool inputs never accept `task_id` or `token`.
- **Pipeline enforcement:** Every MCP call passes through token validation, revocation check, argument validation, scope check, policy evaluation (`DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`), approval verification, and audit logging.
- **Disabled outbound HTTP by default:** `http_fetch` is hidden from MCP tool discovery unless both `CODEDNA_MCP_ENABLE_HTTP_FETCH=true` and a non-empty `CODEDNA_HTTP_ALLOWLIST` are explicitly configured.
- **Human-in-the-loop pause:** Tools matching `REQUIRE_APPROVAL` do **not** execute; MCP returns `status="PENDING_APPROVAL"`, the `approval_id`, and instructions for administrator approval.

## Configuration Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `CODEDNA_TOKEN` | Yes | — | Agent access token issued by `POST /tasks`. |
| `CODEDNA_TASK_ID` | No | — | Optional explicit task UUID bound to the session. |
| `CODEDNA_GATEWAY_URL` | No | — | Base URL of running FastAPI gateway (e.g. `http://127.0.0.1:8000`). Switches mode to `http` when set. |
| `CODEDNA_MCP_MODE` | No | `http` if `CODEDNA_GATEWAY_URL` set, else `direct` | `http` (recommended for live gateway + dashboard) or `direct` (in-process SQLite). |
| `CODEDNA_DB_PATH` | Direct mode | `backend/codedna.db` | SQLite database path when running in `direct` mode. |
| `CODEDNA_MCP_ENABLE_HTTP_FETCH` | No | `false` | Set `true` to expose `http_fetch` on MCP. |
| `CODEDNA_HTTP_ALLOWLIST` | When `http_fetch` enabled | empty | Comma-separated allowlisted domains (e.g. `example.com,httpbin.org`). |

## Starting the MCP Server (Stdio)

Start the FastAPI gateway first (for `http` mode):

```powershell
cd backend
$env:CODEDNA_ADMIN_KEY = "<YOUR_ADMIN_KEY>"
.\venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Then configure your MCP host (Claude Desktop, Cursor, Antigravity, or MCP Inspector) to launch `app.mcp_server`:

```json
{
  "mcpServers": {
    "codedna": {
      "command": "C:\\Users\\Teja\\Code DNA\\backend\\venv\\Scripts\\python.exe",
      "args": ["-m", "app.mcp_server"],
      "env": {
        "PYTHONPATH": "C:\\Users\\Teja\\Code DNA\\backend",
        "CODEDNA_GATEWAY_URL": "http://127.0.0.1:8000",
        "CODEDNA_TASK_ID": "<TASK_ID>",
        "CODEDNA_TOKEN": "<AGENT_TOKEN>",
        "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false"
      }
    }
  }
}
```

## Approval-Required Flow Over MCP

1. An AI agent calls `create_note(content="deploy staging")` via MCP.
2. If a `REQUIRE_APPROVAL` policy matches, MCP returns:
   ```json
   {
     "status": "PENDING_APPROVAL",
     "decision": "PENDING_APPROVAL",
     "tool": "create_note",
     "approval_id": "<APPROVAL_ID>",
     "expires_at": "2026-12-18T02:00:00+00:00",
     "reason": "Requires human approval",
     "instructions": "Tool 'create_note' was NOT executed and requires administrator approval..."
   }
   ```
3. An administrator approves via `POST /approvals/<APPROVAL_ID>/approve` (with `x-admin-key`).
4. The agent retries the exact same MCP call with `approval_id="<APPROVAL_ID>"`. CodeDNA verifies the canonical argument SHA-256 hash, consumes the single-use approval, executes the tool, and writes an `ALLOW` audit log.
