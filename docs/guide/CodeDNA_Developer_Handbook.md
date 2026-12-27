<p align="center">
  <img src="assets/codedna-logo.svg" alt="CodeDNA Logo" width="240" />
</p>

# CodeDNA — Complete Technical Guide & Developer Handbook

**Version:** 1.1.0  
**Documentation Date:** December 27, 2026  
**Repository:** `https://github.com/TejaBharadwajmk/CodeDNA.git`  
**Local Project Path:** `C:\Users\Teja\Code DNA`  
**Tagline:** *Authenticate every agent. Authorize every scope. Govern every sensitive action. Audit every decision.*

---

## Table of Contents

- [Chapter 1 — Introduction to CodeDNA](#chapter-1--introduction-to-codedna)
- [Chapter 2 — Architecture and System Design](#chapter-2--architecture-and-system-design)
- [Chapter 3 — Technology Stack](#chapter-3--technology-stack)
- [Chapter 4 — Prerequisites and Development Environment](#chapter-4--prerequisites-and-development-environment)
- [Chapter 5 — GitHub and Repository Setup](#chapter-5--github-and-repository-setup)
- [Chapter 6 — Local Installation and Execution](#chapter-6--local-installation-and-execution)
- [Chapter 7 — Backend Deep Dive](#chapter-7--backend-deep-dive)
- [Chapter 8 — Frontend Deep Dive](#chapter-8--frontend-deep-dive)
- [Chapter 9 — Agent Security and Permission Model](#chapter-9--agent-security-and-permission-model)
- [Chapter 10 — Security Policy Configuration](#chapter-10--security-policy-configuration)
- [Chapter 11 — Practical Agent Testing](#chapter-11--practical-agent-testing)
- [Chapter 12 — Gmail Integration and Human Approval](#chapter-12--gmail-integration-and-human-approval)
- [Chapter 13 — REST API Reference](#chapter-13--rest-api-reference)
- [Chapter 14 — MCP Integration](#chapter-14--mcp-integration)
- [Chapter 15 — Python SDK](#chapter-15--python-sdk)
- [Chapter 16 — Database Design](#chapter-16--database-design)
- [Chapter 17 — Deployment Guide](#chapter-17--deployment-guide)
- [Chapter 18 — Troubleshooting](#chapter-18--troubleshooting)
- [Chapter 19 — Security Best Practices](#chapter-19--security-best-practices)
- [Chapter 20 — Future Roadmap](#chapter-20--future-roadmap)
- [Glossary](#glossary)
- [Final Deployment Checklist](#final-deployment-checklist)

---

## Chapter 1 — Introduction to CodeDNA

### What Is CodeDNA?
**CodeDNA** is a multi-tenant **Zero-Trust AI Agent Security Gateway and Control Plane**. It is **not** an AI agent builder, prompt orchestrator, or LLM hosting platform. Instead, CodeDNA sits between external AI clients (such as Antigravity, Claude, custom MCP clients, or Python agent services) and sensitive tools, databases, HTTP endpoints, and SaaS integrations (such as Gmail).

### Why AI Agent Security Matters
Traditional API authentication assumes the caller is a deterministic service or an authenticated human. When an LLM decides which tools to call and with what arguments:
- **Prompt injection** in untrusted inputs (emails, web pages, notes) can coerce an agent into invoking destructive tools.
- **Over-privileged credentials** (such as handing a raw Gmail OAuth token or database password to an AI client) expose entire accounts if the model misbehaves.
- **Missing human-in-the-loop binding** in client-side confirmation prompts allows argument substitution or replay attacks if not enforced server-side.
- **Lack of unified auditing** leaves teams unable to prove which agent called which tool, under which policy, and who approved it.

### Core Objectives & Target Users
CodeDNA enforces four principles on every tool call routed through its gateway:
1. **Authenticate every agent** using a unique `task_id` and a 43-character bearer token stored only as a SHA-256 hash.
2. **Authorize every scope** (`notes:read`, `notes:write`, `db:read`, `http:fetch`, `gmail:read`) before policy evaluation.
3. **Govern every action** via centralized workspace policies (`DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`) and single-use, argument-bound human approvals.
4. **Audit every decision** with redacted argument previews, workspace isolation, and a tamper-evident SHA-256 hash chain.

**Target Users:** AI/backend engineers integrating MCP or Python agents, security engineers auditing tool governance, and SaaS teams operating multi-tenant agent workspaces.

### Implemented Capabilities vs. Current Limitations
- **Implemented:** Multi-tenant workspaces & RBAC (`OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER`), agent registration/rotation/revocation/expiry, policy engine with conditions, 10-minute single-use parameter-bound approvals, hash-chained audit logs, local `stdio` MCP, Remote Streamable HTTP MCP (`/mcp/`), `codedna-sdk` Python client, React dashboard, Cloudflare Pages same-site `/api` proxy, and Gmail OAuth 2.0 + PKCE with read-only tools (`gmail_list_messages`, `gmail_get_message`).
- **Partially Implemented / Gaps:** `POST /auth/forgot-password` generates hashed reset tokens in `password_reset_tokens`, and `POST /workspaces/{id}/members` adds existing users by email, but outbound SMTP/SES email delivery is not yet wired; `Integrations.tsx` currently displays developer snippets rather than a **Connect Gmail** OAuth button (backend `/integrations/gmail/*` endpoints are implemented).
- **Important Security Boundary:** CodeDNA governs **only** actions routed through its gateway. Direct credentials given to an AI client outside CodeDNA bypass CodeDNA entirely.

---

## Chapter 2 — Architecture and System Design

CodeDNA separates **Control Plane** operations (human administrators managing workspaces, agents, policies, approvals, and audit logs via the React dashboard) from **Data Plane** operations (AI agents executing tools via `/mcp/`, `stdio` MCP, `codedna-sdk`, or `POST /tools/execute`).

![System Architecture](assets/01_system_architecture.svg)

### Component Responsibilities
- **Frontend (`frontend/dashboard/`):** React 18 + Vite + TypeScript SPA deployed on Cloudflare Pages (`https://codedna-c48.pages.dev`). Uses `functions/api/[[path]].ts` to proxy `/api/*` same-origin to Render, preserving `HttpOnly` cookies and double-submit CSRF tokens.
- **Backend Control Plane & Gateway (`backend/app/main.py`):** FastAPI application serving REST endpoints, mounting `RemoteMCPAuthMiddleware` at `/mcp`, enforcing CORS, rate limiting, and request size limits (`CODEDNA_MAX_BODY_BYTES`).
- **Gateway Pipeline (`backend/app/gateway/proxy.py`):** `execute_tool_request()` is the single mandatory enforcement path for REST, `stdio` MCP, and Remote MCP.
- **Database (`backend/app/database/`):** SQLAlchemy 2.x ORM + Alembic migrations (`0001`–`0005`), running SQLite (WAL mode) locally and PostgreSQL 16 (Neon) in production.

![Tool Execution Lifecycle](assets/03_tool_execution_lifecycle.svg)

---

## Chapter 3 — Technology Stack

| Layer | Technology | Version (Verified) | Why It Is Used |
| :--- | :--- | :--- | :--- |
| **Backend API** | Python / FastAPI / Uvicorn | Python 3.12, FastAPI `0.168.2`, Uvicorn `0.58.0` | Typed async/sync REST API, dependency-injected RBAC, OpenAPI docs |
| **Validation** | Pydantic | `2.14.4` | Strict request/response schemas (`ScopeName`, `ToolRequest`, `PolicyCreate`) |
| **ORM & Migrations** | SQLAlchemy / Alembic | SQLAlchemy `2.1.10`, Alembic `1.20.1` | Dual SQLite/PostgreSQL support, row-level locking, versioned schema migrations |
| **Database** | SQLite / PostgreSQL (Neon) | SQLite (WAL), PostgreSQL 16 (`psycopg==3.3.10`) | Zero-setup local dev & isolated tests; serverless TLS Postgres in production |
| **Agent Protocol** | MCP Python SDK | `mcp==2.3.0` | Official `stdio` and Streamable HTTP (`stateless_http=True`) MCP server |
| **Security & Crypto** | `argon2-cffi`, `PyJWT`, `cryptography` | `25.1.0`, `2.15.1`, `51.0.1` | Argon2id passwords, HS256 session JWTs, Fernet OAuth token encryption |
| **Tool Guards** | `sqlglot`, `httpx` | `sqlglot==30.40.0`, `httpx==0.29.0` | Read-only SQL AST validation; DNS-pinned SSRF-safe HTTP & Gmail API calls |
| **Frontend** | React / TypeScript / Vite / Tailwind | React `18.3`, TS `5.7`, Vite `6.1`, Tailwind `3.4` | Fast SPA dashboard with TanStack Query (`5.66`) and Recharts (`2.15`) |
| **Hosting (Free Tier)** | GitHub + Cloudflare Pages + Render + Neon | — | Git-driven CI/CD, same-site `/api` proxy, Dockerized FastAPI, managed Postgres |

---

## Chapter 4 — Prerequisites and Development Environment

### Required Software (Windows)
1. **Python 3.12:** Install from python.org with *Add Python to PATH* enabled. Verify:
   ```powershell
   python --version
   ```
2. **Node.js 20+ or 22 LTS & npm:** Verify:
   ```powershell
   node --version
   npm --version
   ```
3. **Git for Windows:** Verify:
   ```powershell
   git --version
   ```
4. **VS Code (Recommended):** Open `C:\Users\Teja\Code DNA` and install the Python, Pylance, and ESLint/Tailwind extensions.

### Virtual Environments & Database Notes
- Always activate `backend\venv` (`.\venv\Scripts\Activate.ps1`) so `uvicorn`, `alembic`, and `pytest` use the pinned project dependencies rather than global Python.
- **No local PostgreSQL installation is required** for development: when `DATABASE_URL` is unset, `backend/app/database/session.py` automatically uses `backend/codedna.db` (SQLite with `WAL` mode and `busy_timeout=5000`).

---

## Chapter 5 — GitHub and Repository Setup

CodeDNA is hosted at `https://github.com/TejaBharadwajmk/CodeDNA.git`.

### Cloning & Inspecting Status
```powershell
# Clone the repository into a local folder
git clone https://github.com/TejaBharadwajmk/CodeDNA.git "Code DNA"
cd "Code DNA"

# Check working tree status (ensure .env and *.db are never listed as untracked/modified)
git status
```

### Branching, Committing, Pulling & Pushing
```powershell
# Create and switch to a feature branch
git switch -c feat/policy-updates

# Stage modified files and commit with a clear message
git add .
git commit -m "Describe the specific change"

# Switch back to main/master and pull latest remote changes
git switch master
git pull origin master

# Merge your feature branch and push
git merge feat/policy-updates
git push origin master
```

### History, Reverting, Merge Conflicts & Tags
```powershell
# View concise commit history
git log --oneline -n 15

# Safely undo a pushed commit with a new revert commit
git revert <COMMIT_SHA>

# Resolve a merge conflict: edit conflicted markers (<<<<<<<, =======, >>>>>>>), then:
git add <CONFLICTED_FILE>
git commit -m "Resolve merge conflict in <CONFLICTED_FILE>"

# Tag a release
git tag -a v1.1.0 -m "CodeDNA v1.1.0"
git push origin v1.1.0
```

> **Security Rule:** `.gitignore` excludes `.env`, `.env.*`, `*.pem`, `*.key`, `*.db`, `*.backup`, and `*.sql.gz` while preserving `!.env.example` and `!.env.prod.example`. Never force-add (`git add -f`) secret files.

---

## Chapter 6 — Local Installation and Execution

### Backend Setup (Windows PowerShell)
```powershell
cd "C:\Users\Teja\Code DNA\backend"
python -m venv venv
.\venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .\sdk
```

Generate local secrets and write `backend\.env` (never commit this file):
```powershell
$adminKey  = python -c "import secrets; print(secrets.token_urlsafe(32))"
$jwtSecret = python -c "import secrets; print(secrets.token_urlsafe(32))"
$fernetKey = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

@"
CODEDNA_ADMIN_KEY=$adminKey
CODEDNA_JWT_SECRET=$jwtSecret
CODEDNA_ENCRYPTION_KEY=$fernetKey
CODEDNA_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
CODEDNA_LOG_LEVEL=INFO
"@ | Set-Content -Path .env -Encoding UTF8
```

Run migrations and start FastAPI:
```powershell
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **Health / Readiness:** `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/ready`

### Frontend Setup (Second PowerShell Terminal)
```powershell
cd "C:\Users\Teja\Code DNA\frontend\dashboard"
npm install
npm run dev
```
- **Dashboard URL:** `http://127.0.0.1:5173` (defaults to `http://127.0.0.1:8000` in dev mode via `AuthContext.tsx`).
- **Production Build Check:** `npm run build` (`tsc -b && vite build`).

---

## Chapter 7 — Backend Deep Dive

### Key Modules & Responsibilities

| Module | File Path | Responsibility |
| :--- | :--- | :--- |
| **App Entry & Routes** | `backend/app/main.py` | Loads local `.env`, runs `lifespan` (`get_jwt_secret()`, `init_db()`, `remote_mcp_server.session_manager.run()`), configures CORS, size limit (`1 MiB`), and mounts `/auth`, `/workspaces`, `/integrations`, `/mcp`. |
| **Auth & RBAC** | `backend/app/auth/dependencies.py`, `router.py`, `service.py` | Argon2id hashing, `HS256` JWTs (`15m`), rotating `SHA-256` refresh sessions (`7d`) with reuse detection, double-submit CSRF, `require_workspace_roles(...)`. |
| **Execution Gateway** | `backend/app/gateway/proxy.py` | `create_task_record()`, `rotate_task_token()`, `revoke_task_access()`, `execute_tool_request()`. |
| **Tool Registry & Guards** | `backend/app/gateway/registry.py`, `tools_db.py`, `tools_http.py` | Registers 6 tools; validates `sqlglot` read-only `SELECT` on `notes` (`MAX_QUERY_ROWS=100`); DNS-pinned SSRF-guarded `http_fetch` (`MAX_RESPONSE_BYTES=65536`). |
| **Policy Engine** | `backend/app/policy/engine.py`, `rules.py`, `models.py` | Evaluates enabled workspace policies with `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`. |
| **Approval Service** | `backend/app/approvals/service.py`, `models.py` | 10-min TTL, canonical JSON SHA-256 argument binding, row-locked atomic consumption. |
| **Audit & Crypto** | `backend/app/audit/logger.py`, `database/db.py`, `security/crypto.py` | Redacts sensitive keys/Bearer tokens, appends SHA-256 hash-chained events (`verify_audit_chain()`), Fernet encrypts/decrypts OAuth secrets. |
| **Gmail & MCP** | `backend/app/integrations/*`, `backend/app/mcp_server/*` | PKCE `S256` OAuth, auto-refreshing Gmail client, `stdio` MCP (`server.py`), Streamable HTTP MCP (`remote.py`). |

### Real Code Reference: Fail-Fast JWT Secret (`backend/app/auth/service.py`)
```python
def get_jwt_secret() -> str:
    configured = os.getenv("CODEDNA_JWT_SECRET", "").strip()
    if configured:
        return configured
    if not is_sqlite_url():
        raise RuntimeError(
            "CODEDNA_JWT_SECRET must be configured in production (non-SQLite) deployments"
        )
    return _EPHEMERAL_DEV_SECRET
```
In local SQLite development, missing `CODEDNA_JWT_SECRET` falls back to an ephemeral per-process secret; in PostgreSQL/Neon production (`not is_sqlite_url()`), `lifespan()` calls `get_jwt_secret()` at startup and fails immediately if unset.

---

## Chapter 8 — Frontend Deep Dive

- **Entry & Routing (`src/app/router.tsx`):** Public routes (`/welcome`, `/login`, `/signup`, `/forgot-password`) and protected workspace routes wrapped in `ProtectedLayout` + `AppShell` (`/`, `/agents`, `/agents/:taskId`, `/policies`, `/approvals`, `/audit-logs`, `/team`, `/integrations`, `/documentation`, `/settings`).
- **Auth State (`src/context/AuthContext.tsx`):** Uses `import.meta.env.VITE_CODEDNA_API_URL || (import.meta.env.PROD ? "/api" : "http://127.0.0.1:8000")`. Hydrates user & workspace state on mount via `GET /auth/me` (falling back to `POST /auth/refresh`), polls `/health` every 30 seconds, and exposes `apiConfig` (`baseUrl`, `workspaceId`, `csrfToken`).
- **API Client (`src/services/api.ts`):** `apiRequest()` resolves relative `/api` URLs against `window.location.origin`, sets `credentials: "include"`, attaches `x-workspace-id`, and attaches `x-csrf-token` on non-`GET` requests.
- **Same-Site Proxy (`functions/api/[[path]].ts`):** On Cloudflare Pages, forwards `/api/*` to `https://codedna-api.onrender.com/*`, strips `/api`, preserves `redirect: "manual"`, strips `Domain`, and rewrites `Path=/auth` → `Path=/api/auth` on `Set-Cookie`.

---

## Chapter 9 — Agent Security and Permission Model

![Agent Authentication Flow](assets/02_agent_authentication.svg)

1. **Agent Identity & Token Hashing:** `create_task_record()` (`backend/app/gateway/proxy.py`) generates `task_id = str(uuid4())` and `token = secrets.token_urlsafe(32)` (43 characters). Only `SHA-256(token)` is stored in `tasks.token_hash`, verified via `hmac.compare_digest()`.
2. **Five Enforced Scopes (`backend/app/gateway/models.py`):** `notes:read`, `notes:write`, `db:read`, `http:fetch`, `gmail:read`. Scope checks execute **before** policy evaluation—an `ALLOW` policy never grants a missing scope.
3. **Default-Deny & Precedence:** Without a matching enabled `ALLOW` or `REQUIRE_APPROVAL` policy in the agent's workspace, `evaluate_policy()` returns `DENY` (`Default deny: no matching allow policy`).
4. **Rotation, Revocation & Expiry:**
   - `POST /tasks/{task_id}/rotate` (`OWNER`/`ADMIN`) replaces `token_hash` immediately, invalidating the old token.
   - `POST /tasks/{task_id}/revoke` (`OWNER`/`ADMIN`/`DEVELOPER`) sets `is_revoked = 1` permanently.
   - Optional `expires_in_hours` (`1..8760`) sets `expires_at`; expired tokens fail with `401`.

---

## Chapter 10 — Security Policy Configuration

![Policy Evaluation Precedence](assets/04_policy_evaluation.svg)

Policies are stored in `policies` and evaluated in strict precedence: **`DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`**, with `priority ASC` (lower integer = higher priority within the same decision tier).

### `PolicyCreate` Schema (`backend/app/policy/models.py`)
- `name` (`1..120` chars), `task_id` (agent UUID or `"*"`), `tool_name` (tool name or `"*"`), `decision` (`"ALLOW" | "DENY" | "REQUIRE_APPROVAL"`), `enabled` (`bool`), `priority` (`0..10000`, default `100`), `reason` (`1..500` chars).
- Optional `conditions`: `argument_equals`, `argument_contains`, `argument_regex`, `allowed_domains`, `blocked_domains`, `max_length`.

**Example — `DENY` Policy with `argument_contains`:**
```json
{
  "name": "Block secret keyword in notes",
  "task_id": "*",
  "tool_name": "create_note",
  "decision": "DENY",
  "enabled": true,
  "priority": 10,
  "reason": "Notes containing SECRET are blocked",
  "conditions": {
    "argument_contains": { "content": "SECRET" }
  }
}
```

---

## Chapter 11 — Practical Agent Testing

Run these 8 end-to-end verification steps in PowerShell against your local or deployed gateway (`$BASE = "http://127.0.0.1:8000"` or `"https://codedna-c48.pages.dev/api"`):

1. **Register an Agent (`POST /tasks`)** in the Dashboard **Agents** page with scope `notes:read` (and copy the one-time `access_token` + `task_id`).
2. **Store Token Locally in PowerShell:**
   ```powershell
   $AGENT_TOKEN = "<AGENT_TOKEN>"
   $BASE = "http://127.0.0.1:8000"
   ```
3. **Configure an `ALLOW` Policy** in **Policies** for your agent + tool `list_notes` (`decision: "ALLOW"`).
4. **Execute `list_notes` (`POST /tools/execute`):**
   ```powershell
   $headers = @{ "Content-Type" = "application/json"; "x-codedna-token" = $AGENT_TOKEN }
   $body = @{ tool_name = "list_notes"; arguments = @{} } | ConvertTo-Json
   Invoke-RestMethod -Uri "$BASE/tools/execute" -Method Post -Headers $headers -Body $body
   ```
   - **Expected (`200 OK`):** `{"decision": "ALLOW", "tool": "list_notes", "result": {"notes": [...], "count": ...}}`.
5. **Verify Audit Log & Telemetry:** Refresh **Audit Logs** (shows `ALLOW` for `list_notes`) and **Agents** (status updates from `Never Connected` to `Connected / Recently Active`, `execution_count = 1`).
6. **Attempt Unauthorized Action (`create_note` without `notes:write`):**
   ```powershell
   $badBody = @{ tool_name = "create_note"; arguments = @{ content = "Unauthorized write" } } | ConvertTo-Json
   Invoke-RestMethod -Uri "$BASE/tools/execute" -Method Post -Headers $headers -Body $badBody
   ```
7. **Verify Block (`403 Forbidden`):** Gateway rejects with `BLOCKED: Task does not have notes:write permission` and writes a `BLOCK` event to workspace **Audit Logs**.
8. **Revoke Agent Token & Re-test:** Click **Revoke** on the agent in **Agent Details**, then re-run Step 4. Gateway rejects with **`403 Forbidden`** (`BLOCKED: Task access token has been revoked`).

---

## Chapter 12 — Gmail Integration and Human Approval

![Gmail OAuth Flow](assets/06_gmail_oauth.svg)

### Google Cloud & Backend Setup
1. In Google Cloud Console, enable the **Gmail API**, configure the OAuth Consent Screen (add your Gmail under *Test users* if in **Testing** mode), and create a **Web application** OAuth 2.0 Client ID.
2. Register the Authorized Redirect URI:
   - Local: `http://127.0.0.1:8000/integrations/gmail/callback`
   - Production (Cloudflare Pages Proxy): `https://codedna-c48.pages.dev/api/integrations/gmail/callback`
3. Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, and `CODEDNA_ENCRYPTION_KEY` (Fernet key) on the backend.

### How Google Consent Differs from CodeDNA Human Approval
- **Google OAuth Consent** authorizes *CodeDNA's server* (once) to hold an encrypted `gmail.readonly` refresh token for the workspace. The AI agent never sees this token.
- **CodeDNA Human Approval (`REQUIRE_APPROVAL`)** governs *each individual tool invocation* by an AI agent, pausing execution until a workspace `OWNER`/`ADMIN` approves that exact `(task_id, tool_name, SHA-256(arguments))` request in **Approval Center**.

![Approval Lifecycle](assets/05_approval_lifecycle.svg)

### Governed Gmail Tools & Approval Flow
- **Registered Tools (`gmail:read` scope):**
  - `gmail_list_messages`: accepts `max_results` (`1..25`), optional `query`, optional `page_token`; returns `id` and `threadId` pairs.
  - `gmail_get_message`: accepts `message_id`; returns `From`, `To`, `Subject`, `Date`, and `snippet` only (`format=metadata`, no attachments or full email bodies).
- **Dashboard Gap Note:** Backend `/integrations/gmail/connect`, `/integrations/gmail/callback` (returns JSON), `GET /integrations`, and `DELETE /integrations/{id}` are complete, while `Integrations.tsx` currently displays developer snippets rather than a **Connect Gmail** button (users can initiate `GET /api/integrations/gmail/connect` directly in an authenticated browser tab while the UI button is pending).

---

## Chapter 13 — REST API Reference

All workspace endpoints require either a browser session (`codedna_access` cookie + `x-csrf-token` on mutations + `x-workspace-id`) or `x-admin-key` (platform admin). Agent tool execution uses `x-codedna-token`.

| Group | Method & Path | Auth / Roles | Purpose |
| :--- | :--- | :--- | :--- |
| **Health** | `GET /`, `GET /health`, `GET /ready` | Public | Service banner, liveness (`200`), DB readiness (`SELECT 1`, `200`/`503`) |
| **Auth** | `POST /auth/register`, `POST /auth/login` | Public (rate-limited) | Create user + default workspace / authenticate; sets cookies + returns `csrf_token` |
| **Auth** | `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | Cookie/Session (+ CSRF) | Rotate refresh token, revoke session, fetch current user & workspaces |
| **Auth** | `POST /auth/forgot-password`, `POST /auth/reset-password` | Public (rate-limited) | Create single-use 30m reset token / reset password |
| **Workspaces** | `GET /workspaces`, `POST /workspaces`, `POST /workspaces/{id}/switch` | User Session (+ CSRF) | List, create (`OWNER`), and switch active workspace |
| **Workspaces** | `PATCH /workspaces/{id}`, `DELETE /workspaces/{id}` | `OWNER` + CSRF | Rename or delete workspace |
| **Members** | `GET /workspaces/{id}/members` | Member | List workspace members |
| **Members** | `POST/PATCH/DELETE /workspaces/{id}/members...` | `OWNER` + CSRF | Add user by email, update role, remove member |
| **Agents** | `POST /tasks`, `POST /tasks/{id}/revoke` | `OWNER`, `ADMIN`, `DEVELOPER` | Register agent (one-time token) / permanently revoke token |
| **Agents** | `POST /tasks/{id}/rotate` | `OWNER`, `ADMIN` | Rotate agent token (`expires_in_hours` optional) |
| **Agents** | `GET /tasks`, `GET /tasks/{id}`, `GET /tools` | All workspace roles | List/inspect agents (no `token_hash`) and registered tools |
| **Gateway** | `POST /tools/execute` | `x-codedna-token` | Execute governed tool (`200` `ALLOW`, `202` `PENDING_APPROVAL`, `401`/`403`/`409`) |
| **Policies** | `GET /policies`, `GET /policies/{id}` | All workspace roles | List/inspect workspace policies |
| **Policies** | `POST /policies`, `PATCH /policies/{id}`, `DELETE /policies/{id}` | `OWNER`, `ADMIN` | Create, update, or delete policies |
| **Approvals** | `GET /approvals`, `GET /approvals/{id}` | All workspace roles | List/inspect approval requests |
| **Approvals** | `POST /approvals/{id}/approve`, `POST /approvals/{id}/reject` | `OWNER`, `ADMIN` | Approve or reject `PENDING` request once |
| **Integrations** | `GET /integrations/gmail/connect` | `OWNER`, `ADMIN` | Start PKCE Gmail OAuth (`302` to Google) |
| **Integrations** | `GET /integrations/gmail/callback` | Google OAuth `state` | Complete PKCE OAuth and store Fernet-encrypted tokens |
| **Integrations** | `GET /integrations`, `GET/DELETE /integrations/{id}` | `OWNER`, `ADMIN` | List/inspect/disconnect workspace integrations |
| **Audit** | `GET /audit-logs` | All workspace roles | Filter workspace audit logs (`task_id`, `decision`, `tool_name`, `search`, `date_from`, `date_to`) |
| **Audit** | `GET /audit-logs/verify` | Platform `x-admin-key` | Verify SHA-256 audit hash chain integrity |
| **Remote MCP** | `POST / GET / DELETE /mcp/` | `Authorization: Bearer` or `x-codedna-token` | Stateless multi-tenant MCP Streamable HTTP endpoint |

---

## Chapter 14 — MCP Integration

![MCP Communication](assets/07_mcp_communication.svg)

CodeDNA implements MCP (`mcp==2.3.0`) over both **local `stdio`** (`python -m app.mcp_server`) and **Remote Streamable HTTP** (`/mcp/`, `stateless_http=True`, `json_response=True`). Both expose `list_notes`, `create_note`, `query_database`, `gmail_list_messages`, `gmail_get_message`, and opt-in `http_fetch`.

### Remote Streamable HTTP Client Configuration
```json
{
  "mcpServers": {
    "codedna-remote": {
      "url": "https://codedna-api.onrender.com/mcp/",
      "headers": {
        "Authorization": "Bearer <AGENT_TOKEN>"
      }
    }
  }
}
```
Verify live Remote MCP connectivity with `backend/scripts/verify_remote_mcp.py`:
```powershell
cd "C:\Users\Teja\Code DNA\backend"
$env:CODEDNA_TOKEN = "<AGENT_TOKEN>"
$env:CODEDNA_MCP_URL = "http://127.0.0.1:8000/mcp/"
.\venv\Scripts\python.exe scripts/verify_remote_mcp.py
```

### Local `stdio` MCP Client Configuration
```json
{
  "mcpServers": {
    "codedna": {
      "command": "C:/Users/Teja/Code DNA/backend/venv/Scripts/python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "C:/Users/Teja/Code DNA/backend",
      "env": {
        "CODEDNA_GATEWAY_URL": "http://127.0.0.1:8000",
        "CODEDNA_TASK_ID": "<TASK_ID>",
        "CODEDNA_TOKEN": "<AGENT_TOKEN>",
        "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false"
      }
    }
  }
}
```

---

## Chapter 15 — Python SDK

Install locally in editable mode from `backend/`: `pip install -e .\sdk`.

```python
import os
from codedna import CodeDNAClient, CodeDNAAuthenticationError, CodeDNAAuthorizationError

with CodeDNAClient(
    base_url="http://127.0.0.1:8000",
    token=os.environ["CODEDNA_TOKEN"],
    task_id=os.environ.get("CODEDNA_TASK_ID"),
    timeout=10.0,
) as client:
    diag = client.test_connection("list_notes")
    print("Status:", diag["status"])
    try:
        res = client.execute_tool("list_notes", arguments={})
        if res.decision == "PENDING_APPROVAL":
            print("Approval required:", res.approval_id)
        else:
            print("Result:", res.result)
    except (CodeDNAAuthenticationError, CodeDNAAuthorizationError) as exc:
        print(f"Rejected ({exc.status_code}): {exc.message}")
```

**Public `CodeDNAClient` Methods:** `execute_tool()`, `test_connection()`, `create_task()` (admin), `get_task()` (admin), `list_tools()` (admin), `get_audit_logs()` (admin), `close()`.

---

## Chapter 16 — Database Design

![Database ER Diagram](assets/08_database_er.svg)

Alembic manages 11 tables across 5 sequential revisions (`0001_initial_schema` → `0002_multi_tenant_saas` → `0003_agent_connection_telemetry` → `0004_workspace_integrations` → `0005_oauth_states`):
- **Auth & Workspaces:** `users`, `workspaces`, `workspace_memberships` (`uq_workspace_user`), `refresh_sessions` (`family_id`, `token_hash`), `password_reset_tokens`.
- **Gateway & Governance:** `tasks` (`token_hash`, `is_revoked`, `expires_at`, `last_used_at`, `execution_count`), `policies` (`ix_policies_workspace_enabled`), `approvals` (`arguments_hash`, `status`, `expires_at`), `audit_logs` (`prev_hash`, `event_hash`, `ix_audit_logs_workspace_created`), `notes`.
- **Integrations:** `workspace_integrations` (`uq_ws_provider_email`, `encrypted_access_token`, `encrypted_refresh_token`), `oauth_states` (`state_hash`, `encrypted_code_verifier`, `consumed_at`).

---

## Chapter 17 — Deployment Guide (Free-Tier Production Stack)

CodeDNA is deployed using a zero-cost production architecture: **GitHub** (source) + **Neon** (PostgreSQL) + **Render** (FastAPI Docker web service) + **Cloudflare Pages** (React SPA + same-site `/api` proxy).

![Deployment Architecture](assets/09_deployment_architecture.svg)

### 1. Neon PostgreSQL
Create a Neon project and copy the TLS connection string (`postgresql://<USER>:<PASSWORD>@<HOST>/<DB>?sslmode=require`). Run `alembic upgrade head` against `DATABASE_URL` before routing traffic.

### 2. Render Web Service (`https://codedna-api.onrender.com`)
Connect the GitHub repository (root `backend/`, `Dockerfile`), and configure environment variables:
- `DATABASE_URL=<NEON_POSTGRES_URL>`
- `CODEDNA_ADMIN_KEY=<STRONG_SECRET>`
- `CODEDNA_JWT_SECRET=<STRONG_SECRET>` (mandatory in PostgreSQL mode)
- `CODEDNA_ENCRYPTION_KEY=<FERNET_KEY>`
- `CODEDNA_COOKIE_SECURE=true`
- `CODEDNA_CORS_ORIGINS=https://codedna-c48.pages.dev`
- `CODEDNA_MCP_ALLOWED_HOSTS=codedna-api.onrender.com`
- `CODEDNA_MCP_ALLOWED_ORIGINS=https://codedna-c48.pages.dev,https://codedna-api.onrender.com`
- `GOOGLE_CLIENT_ID=<GOOGLE_CLIENT_ID>`, `GOOGLE_CLIENT_SECRET=<GOOGLE_CLIENT_SECRET>`, `GOOGLE_REDIRECT_URI=https://codedna-c48.pages.dev/api/integrations/gmail/callback`

### 3. Cloudflare Pages (`https://codedna-c48.pages.dev`)
- Root directory: `frontend/dashboard`, Build command: `npm run build`, Output directory: `dist`.
- Build environment variables: `VITE_CODEDNA_API_URL=/api`, `VITE_MCP_URL=https://codedna-api.onrender.com/mcp/`.
- `frontend/dashboard/functions/api/[[path]].ts` automatically proxies `/api/*` → `https://codedna-api.onrender.com/*`, rewriting `Path=/auth` → `Path=/api/auth` and stripping `Domain` so all session/CSRF cookies are first-party host-only cookies.

### Free-Tier Operational Limitations
- **Render Free Tier Cold Starts:** Free web services spin down after inactivity, causing a 30–60s cold start on the first request.
- **Per-Process Rate Limiter:** `SlidingWindowRateLimiter` is in-memory per Render instance.

---

## Chapter 18 — Troubleshooting

| Error | Likely Cause | Fix |
| :--- | :--- | :--- |
| `401 Invalid or expired session` on `GET /tools` | Sent an **agent token** instead of a user session or `x-admin-key`. | Use `POST /tools/execute` (`x-codedna-token`) or `/mcp/` (`Bearer`) for agent tokens. |
| `401 Invalid task credentials` | Extra whitespace/quotes in `$AGENT_TOKEN`, wrong token, or rotated token. | Rotate token in **Agent Details** and copy the exact 43-char token. |
| `403 CSRF token validation failed` | Missing `x-csrf-token` header or cross-site cookie mismatch. | Route browser API calls through `/api` (same-site Pages proxy). |
| `403 BLOCKED: Task does not have <scope> permission` | Agent lacks the tool's `required_scope`. | Register a new agent with the required scope. |
| `403 BLOCKED by policy: Default deny` | No matching enabled `ALLOW` or `REQUIRE_APPROVAL` policy. | Create a matching policy on the **Policies** page. |
| `421 Invalid Host header` on `/mcp/` | `Host` header not in `CODEDNA_MCP_ALLOWED_HOSTS`. | Set `CODEDNA_MCP_ALLOWED_HOSTS=codedna-api.onrender.com`. |
| `RuntimeError: CODEDNA_JWT_SECRET must be configured` | `CODEDNA_JWT_SECRET` omitted while `DATABASE_URL` points to PostgreSQL. | Set a 32+ char `CODEDNA_JWT_SECRET` in Render env vars. |

---

## Chapter 19 — Security Best Practices

- Never store or log plaintext `CODEDNA_TOKEN`, `CODEDNA_ADMIN_KEY`, `CODEDNA_JWT_SECRET`, `CODEDNA_ENCRYPTION_KEY`, or `GOOGLE_CLIENT_SECRET`.
- Back up `CODEDNA_ENCRYPTION_KEY` in a separate password manager/vault—losing it invalidates all stored Gmail OAuth tokens.
- Keep `CODEDNA_COOKIE_SECURE=true` and explicit `CODEDNA_CORS_ORIGINS` / `CODEDNA_MCP_ALLOWED_*` allowlists in production.
- Assign least-privilege scopes (`notes:read` rather than `notes:write`, `gmail:read` only to Gmail agents) and use `REQUIRE_APPROVAL` on sensitive actions.
- Periodically verify `GET /audit-logs/verify` (`x-admin-key`) and rotate/revoke agent tokens promptly on suspected compromise.

---

## Chapter 20 — Future Roadmap

*(Planned items below are **not** yet implemented in the codebase.)*
- **Planned:** **Connect Gmail** button and connected-account status card directly inside `Integrations.tsx`, plus OAuth callback redirect back to `/integrations`.
- **Planned:** Outbound SMTP / transactional email delivery for `/auth/forgot-password` and workspace invitations.
- **Planned:** Additional governed SaaS integrations (Google Drive, Slack, GitHub) using `WorkspaceIntegrationModel`.
- **Planned:** Scoped Gmail write/draft tools gated by mandatory `REQUIRE_APPROVAL` policies, plus Redis-backed distributed rate limiting.

---

## Glossary

- **Agent / Task (`task_id`):** A registered AI agent identity with assigned scopes and a hashed 43-char access token.
- **Default Deny:** Security baseline where every tool call is blocked unless an explicit enabled `ALLOW` or `REQUIRE_APPROVAL` policy matches.
- **Fernet:** Authenticated symmetric encryption (`AES-128-CBC` + `HMAC-SHA256`) used to encrypt OAuth tokens at rest.
- **MCP (Model Context Protocol):** Standard protocol (`stdio` and Streamable HTTP) for connecting AI clients to governed tools.
- **PKCE (`S256`):** Proof Key for Code Exchange protecting the Gmail OAuth Authorization Code flow against interception.

---

## Final Deployment Checklist

- [ ] `CODEDNA_JWT_SECRET`, `CODEDNA_ADMIN_KEY`, and `CODEDNA_ENCRYPTION_KEY` generated and set on Render.
- [ ] `CODEDNA_COOKIE_SECURE=true` and `CODEDNA_CORS_ORIGINS=https://codedna-c48.pages.dev` set on Render.
- [ ] `CODEDNA_MCP_ALLOWED_HOSTS=codedna-api.onrender.com` and `CODEDNA_MCP_ALLOWED_ORIGINS` set on Render.
- [ ] `alembic upgrade head` executed against Neon PostgreSQL (`0005_oauth_states`).
- [ ] Cloudflare Pages built with `VITE_CODEDNA_API_URL=/api` and `functions/api/[[path]].ts` deployed.
- [ ] `/api/health` (`200`) and `/api/ready` (`200`) verified in browser.
- [ ] Agent registration, `ALLOW` execution, `BLOCK` scope enforcement, `REQUIRE_APPROVAL` flow, and token revocation verified.
