# CodeDNA AI Security Control Center (Dashboard)

The React + TypeScript dashboard (`frontend/dashboard`) provides a dark-mode Zero-Trust security operations interface over the CodeDNA FastAPI gateway.

## Implemented Pages

1. **Security Overview (`/`):** Real-time counts (Total Agents, Active Agents, Tool Executions, Blocked Requests, Pending Approvals, Total Policies), Recharts decision timeline (`ALLOW` / `BLOCK` / `PENDING_APPROVAL`), recent audit table, pending approvals panel, and active/revoked agent panel.
2. **Agent Management (`/agents`, `/agents/:taskId`):** Searchable/filterable agent table, `+ Register Agent` modal with scope selection (`notes:read`, `notes:write`, `db:read`, `http:fetch`), one-time token reveal (held only in modal memory, never persisted), agent detail view, and confirmed token revocation.
3. **Policy Management (`/policies`):** Policy precedence banner (`DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`), policy table, enable/disable toggle, delete confirmation, and structured `PolicyCreate` / `PolicyUpdate` condition builder (`argument_contains`, `argument_regex`, `argument_equals`, `max_length`, `allowed_domains`, `blocked_domains`) with live JSON preview.
4. **Human Approval Center (`/approvals`):** Status tabs (`Pending`, `Approved`, `Rejected`, `Expired`, `Consumed`) with live counts, immutable detail drawer showing canonical SHA-256 hash and redacted arguments preview, and confirmed Approve / Reject actions.
5. **Audit Log Explorer (`/audit-logs`):** Server-side filtered explorer (`search`, `task_id`, `tool_name`, `decision`, `date_from`/`date_to`) with slide-over detail drawer.
6. **Integrations & Docs (`/integrations`, `/documentation`):** Copyable REST, MCP stdio, and Python SDK snippets matching the actual backend contract plus live `/health` status.
7. **Settings (`/settings`):** Gateway URL configuration, live `/health` connection check, environment label, and memory-only admin key authentication.

## Authentication & Security Model

- Admin keys (`x-admin-key`) are held strictly in React memory (`AuthContext`) and never persisted to `localStorage` or `sessionStorage`.
- `GET /health` drives the Topbar connection indicator (`Connected` / `Checking` / `Disconnected`).
- Backend CORS is controlled via `CODEDNA_CORS_ORIGINS` (defaulting to `http://localhost:5173,http://127.0.0.1:5173`).

## Running Locally

```powershell
cd "c:\Users\Teja\Code DNA\frontend\dashboard"
npm install
npm run dev
```

Run tests and production build:

```powershell
npm test
npm run build
```
