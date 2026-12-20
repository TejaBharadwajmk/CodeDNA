<p align="center">
  <img src="frontend/dashboard/public/assets/codedna-logo.svg" alt="CodeDNA Logo" width="240" />
</p>

<h1 align="center">CodeDNA — Zero-Trust AI Agent Security Gateway &amp; Control Plane</h1>

<p align="center">
  <strong>Authenticate every agent. Authorize every scope. Govern every sensitive action. Audit every decision.</strong>
</p>

---

## Table of Contents

1. [Project Introduction](#1-project-introduction)
2. [The Problem & Solution](#2-the-problem--solution)
3. [How CodeDNA Works](#3-how-codedna-works)
4. [Core Capabilities](#4-core-capabilities)
5. [Technology Stack](#5-technology-stack)
6. [Architecture & Repository Structure](#6-architecture--repository-structure)
7. [Security Architecture](#7-security-architecture)
8. [Local Development Setup](#8-local-development-setup)
9. [Environment Variables Reference](#9-environment-variables-reference)
10. [REST & MCP API Documentation](#10-rest--mcp-api-documentation)
11. [MCP Integration Guide (stdio & Remote Streamable HTTP)](#11-mcp-integration-guide-stdio--remote-streamable-http)
12. [Gmail OAuth & Governed Read-Only Integration Guide](#12-gmail-oauth--governed-read-only-integration-guide)
13. [Python SDK Guide](#13-python-sdk-guide)
14. [Policy & Human-in-the-Loop Approval Tutorials](#14-policy--human-in-the-loop-approval-tutorials)
15. [Dashboard User Guide](#15-dashboard-user-guide)
16. [Testing & Quality Assurance](#16-testing--quality-assurance)
17. [Docker & Production Deployment](#17-docker--production-deployment)
18. [Operational Security Checklist](#18-operational-security-checklist)
19. [Troubleshooting](#19-troubleshooting)
20. [Current Limitations & Roadmap](#20-current-limitations--roadmap)
21. [Contributing & Licensing](#21-contributing--licensing)
22. [Frequently Asked Questions (FAQ)](#22-frequently-asked-questions-faq)

---

## 1. Project Introduction

**CodeDNA** is a developer-first, multi-tenant **AI Agent Security Gateway and Control Plane** that enforces zero-trust authentication, least-privilege scopes, centralized policy evaluation, single-use human approvals, and tamper-evident audit logging across tool calls made by AI agents.

> **Important Positioning:** CodeDNA is **not** an AI agent builder, prompt framework, or LLM hosting service. CodeDNA is the **security and governance enforcement layer** placed between existing AI clients (such as Claude, Antigravity, custom MCP clients, or Python agent scripts) and external tools, databases, HTTP APIs, and SaaS integrations (such as Gmail).

### Who CodeDNA Is Built For

- **Application & AI Engineers** connecting MCP-compatible AI assistants or Python agents to internal data and customer SaaS accounts without handing raw OAuth tokens or database credentials to the model.
- **Security & Platform Teams** requiring deterministic, server-side policy enforcement (`ALLOW`, `DENY`, `REQUIRE_APPROVAL`), human-in-the-loop gates, instant credential revocation, and workspace-isolated audit trails.
- **SaaS Builders & Technical Evaluators** reviewing a multi-tenant control plane with workspace RBAC, encrypted OAuth integration storage, and dual-mode (local SQLite / production PostgreSQL) persistence.

---

## 2. The Problem & Solution

### Why Traditional Authentication Fails for AI Agents

When developers connect AI agents directly to external APIs, databases, or local MCP servers using personal API keys or broad OAuth tokens:

1. **Over-privileged credentials:** An agent given direct mailbox or database credentials can execute unintended queries or access data far beyond its assigned task.
2. **Prompt injection & tool misuse:** Untrusted content (such as an incoming email or web page) can instruct an LLM to invoke tools with malicious arguments.
3. **No human-in-the-loop cryptographic binding:** Naive "ask the user in chat" prompts are enforced by the client UI rather than the resource server, and do not cryptographically bind an approval to a specific agent identity, tool, and immutable argument payload.
4. **Shared or leaked secrets:** Storing third-party OAuth tokens on developer laptops or passing credentials in LLM-controlled tool arguments exposes secrets to exfiltration.
5. **Fragmented visibility:** Teams lack a unified, tamper-evident audit log showing which agent requested which tool, which policy matched, and who approved it.

### How CodeDNA Solves This

CodeDNA interposes a mandatory **9-step Zero-Trust execution pipeline** (`execute_tool_request()`) in front of every governed tool:

- **Unique Agent Identity:** Every registered agent receives a unique `task_id` and a high-entropy 43-character bearer token stored exclusively as a **SHA-256 hash**.
- **Two-Layer Authorization (Scopes + Policies):** An agent must possess the tool's required scope (e.g., `gmail:read`) **and** match an explicit `ALLOW` or `REQUIRE_APPROVAL` policy. Policies never grant permissions outside the agent's assigned scopes, and **Default Deny** is always enforced.
- **Cryptographically Bound Human Approvals:** `REQUIRE_APPROVAL` pauses execution without running the tool and creates a 10-minute, single-use approval record bound to `(workspace_id, task_id, tool_name, SHA-256(canonical_json(arguments)))`.
- **Server-Side Encrypted Integrations:** External OAuth credentials (such as Gmail access and refresh tokens) are encrypted at rest with **Fernet** (`AES-128-CBC` + `HMAC-SHA256`) and decrypted only inside the gateway during authorized execution—never exposed to the AI client.
- **Workspace-Scoped, Hash-Chained Auditing:** Every `ALLOW`, `BLOCK`, `PENDING_APPROVAL`, and OAuth lifecycle event is recorded with sensitive arguments redacted and linked into a SHA-256 hash chain.

---

## 3. How CodeDNA Works

### End-to-End Architecture Diagram

```mermaid
flowchart TD
    User["Customer / Security Admin"] -->|"HTTPS Browser Session + CSRF"| Dash["CodeDNA React Dashboard"]
    Dash -->|"REST API (/auth, /workspaces, /tasks, /policies, /approvals, /integrations, /audit-logs)"| API["FastAPI Control Plane"]

    Agent["AI Client (Antigravity / Claude / Custom Agent)"] -->|"Remote MCP (/mcp/) or stdio MCP or Python SDK"| Ingress["Gateway Ingress"]
    Ingress -->|"execute_tool_request()"| Auth["1-3. Agent Identity, SHA-256 Token, Revocation & Expiry"]
    Auth --> Validate["4. Tool Lookup & Argument Schema Validation"]
    Validate --> Scope["5. Least-Privilege Scope Check"]
    Scope --> Policy["6. Policy Engine (DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY)"]

    Policy -->|"DENY or Default Deny"| Block["Reject Request"]
    Policy -->|"REQUIRE_APPROVAL (no approval_id)"| Pend["7a. Create Bound Pending Approval (10-min TTL)"]
    Policy -->|"ALLOW or Verified approval_id"| Exec["8. Governed Tool Handler"]

    Pend -->|"Human Approves in Dashboard"| Dash
    Exec --> Notes["Workspace Notes"]
    Exec --> SQL["Read-Only SQL (sqlglot)"]
    Exec --> HTTP["SSRF-Guarded HTTP Fetch"]
    Exec --> Gmail["Workspace Gmail API (Fernet-Encrypted OAuth)"]

    Block --> Audit["9. Redacted & Hash-Chained Audit Log"]
    Pend --> Audit
    Exec --> Audit
    Audit -->|"Workspace-Isolated Queries"| Dash
```

### Human-in-the-Loop Approval Sequence

```mermaid
sequenceDiagram
    autonumber
    participant Client as AI Client (MCP / SDK)
    participant GW as CodeDNA Gateway
    participant DB as SQLite / PostgreSQL
    participant Admin as Workspace Owner / Admin

    Client->>GW: Call tool (e.g. gmail_get_message, args={message_id})
    GW->>DB: Verify agent token hash, revocation, expiry & gmail:read scope
    GW->>DB: Evaluate workspace policies -> REQUIRE_APPROVAL
    GW->>DB: Insert PENDING approval bound to (task_id, tool_name, SHA-256(args))
    GW->>DB: Append PENDING_APPROVAL audit event
    GW-->>Client: Return PENDING_APPROVAL + approval_id (tool NOT executed)

    Admin->>GW: POST /approvals/{approval_id}/approve
    GW->>DB: Lock row & transition status PENDING -> APPROVED

    Client->>GW: Retry tool with exact args + approval_id
    GW->>DB: Revalidate token, revocation, expiry, scope & current policy
    GW->>DB: Lock approval row, verify task_id + tool_name + args_hash + expiry
    GW->>DB: Atomically transition APPROVED -> CONSUMED
    GW->>GW: Execute tool handler & record_task_usage()
    GW->>DB: Append ALLOW audit event
    GW-->>Client: Return ALLOW + tool result

    Client->>GW: Replay same approval_id
    GW->>DB: Detect status == CONSUMED -> Append BLOCK audit event
    GW-->>Client: Reject ("Approval request has already been consumed")
```

---

## 4. Core Capabilities

All capabilities listed below are implemented and verified in the current repository:

| Capability | Summary | Practical Example |
| :--- | :--- | :--- |
| **Multi-Tenant Workspaces & RBAC** | Users can own or belong to multiple isolated workspaces with `OWNER`, `ADMIN`, `DEVELOPER`, and `VIEWER` roles. | A user creates separate `Staging` and `Production` workspaces and assigns `VIEWER` access to an auditor. |
| **Agent Registration & Lifecycle** | Generates a unique `task_id` and a one-time 43-character token (`secrets.token_urlsafe(32)`), supporting optional TTL (`expires_in_hours`), live token rotation, and instant revocation. | Register `gmail-triage-agent` with `gmail:read` expiring in 24 hours; rotate its token from the dashboard without recreating policies. |
| **Scope-Based Authorization** | Five enforced scopes: `notes:read`, `notes:write`, `db:read`, `http:fetch`, `gmail:read`. | An agent with only `notes:read` attempting `create_note` is immediately blocked and audited, even if a wildcard policy exists. |
| **Centralized Policy Engine** | Evaluates workspace policies with strict precedence `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`, priorities (`0–10000`), wildcards (`*`), and optional argument conditions (`argument_equals`, `argument_contains`, `argument_regex`, `allowed_domains`, `blocked_domains`, `max_length`). | Allow `query_database` for `analytics-agent`, require approval for `gmail_get_message`, and block queries matching a sensitive regex. |
| **Human-in-the-Loop Approvals & Replay Protection** | Single-use approvals with 10-minute expiration, canonical JSON SHA-256 argument binding, and database row locking (`BEGIN IMMEDIATE` on SQLite / `SELECT ... FOR UPDATE` on PostgreSQL). | Changing `{"content": "hello"}` to `{"content": "drop"}` after human approval fails `Approval argument integrity check failed`. |
| **Governed Gmail Integration** | Full Google OAuth 2.0 Authorization Code + PKCE (`S256`) flow, Fernet-encrypted token storage, automatic expired-token refresh, and read-only tools (`gmail_list_messages`, `gmail_get_message`). | An MCP assistant lists up to 25 message IDs or reads `From`, `To`, `Subject`, `Date`, and `snippet` without ever seeing the user's Google OAuth token or full email body/attachments. |
| **Dual MCP Transports (stdio & Remote HTTP)** | Supports local subprocess `stdio` (`python -m app.mcp_server`) and multi-tenant Streamable HTTP (`POST/GET/DELETE /mcp/`, `stateless_http=True`, `mcp==2.3.0`). | Connect Antigravity or custom MCP clients over HTTP using `Authorization: Bearer <AGENT_TOKEN>` with per-request `ContextVar` isolation. |
| **Python SDK (`codedna-sdk`)** | Typed `httpx` + `pydantic` client (`CodeDNAClient`) with context-manager lifecycle, connection diagnostics (`test_connection()`), and structured exceptions. | Call `client.execute_tool("list_notes", {})` from a Python agent service with automatic timeout and error classification. |
| **Built-in Hardened Tools** | `list_notes`, `create_note`, `query_database` (`sqlglot` AST validation, `notes` table only, 100-row cap), and opt-in `http_fetch` (domain allowlist, DNS-rebinding IP pinning, private-IP SSRF blocking, 64 KiB cap). | Run `SELECT id, content FROM notes` safely while `DROP TABLE` or `SELECT * FROM users` is rejected before execution. |
| **Workspace Audit Logs & Hash Chain** | Records every security decision with secret redaction, workspace filtering, and platform-level SHA-256 hash-chain verification (`GET /audit-logs/verify`). | Filter blocked or pending events by agent, tool, decision, search term, or date range in the dashboard. |

---

## 5. Technology Stack

| Layer | Technologies Used in Repository |
| :--- | :--- |
| **Backend Gateway & API** | Python 3.12, FastAPI `0.168.2`, Starlette `1.10.0`, Pydantic `2.14.4`, Uvicorn `0.58.0` |
| **Database & Migrations** | SQLAlchemy `2.1.10` (2.x ORM), Alembic `1.20.1`, SQLite (WAL mode, local dev & tests), PostgreSQL 16 (`psycopg` `3.3.10` for production/Docker) |
| **AI Agent Connectivity** | Official Python MCP SDK (`mcp==2.3.0` — `stdio` and Streamable HTTP transports), `codedna-sdk` (`httpx`, `pydantic`) |
| **Authentication & Cryptography** | `argon2-cffi` (Argon2id user password hashing), `PyJWT` (`HS256` access tokens), `cryptography` (Fernet `AES-128-CBC` + `HMAC-SHA256` OAuth secret encryption), Python `hashlib`/`hmac`/`secrets` (SHA-256 token & argument hashing, constant-time comparisons) |
| **SQL & Network Security** | `sqlglot` `30.40.0` (SQL AST parsing & read-only enforcement), `httpx` `0.29.0` (outbound Gmail API & DNS-pinned `http_fetch`) |
| **Frontend Control Plane** | React `18.3`, TypeScript `5.7`, Vite `6`, Tailwind CSS `3.4`, TanStack Query `5.66`, React Router `7.1`, Lucide React, Recharts `2.15` |
| **Containers & Deployment** | Docker multi-stage builds (`python:3.12-slim`, `node:22-alpine`, `nginxinc/nginx-unprivileged:1.27-alpine`), Docker Compose (`docker-compose.yml` & `docker-compose.prod.yml`), Caddy 2 reverse proxy (`Caddyfile`), AWS Terraform templates (`infra/terraform/` for ECS/RDS/S3/CloudFront) |
| **Testing & CI** | `pytest` `9.2.0`, `pytest-asyncio`, Vitest `3`, React Testing Library, GitHub Actions (`.github/workflows/ci.yml`) |

---

## 6. Architecture & Repository Structure

### Component Responsibilities

1. **Control Plane API (`backend/app/auth`, `workspaces`, `policy`, `approvals`, `integrations`, `main.py`):** Authenticates human users via `HttpOnly` JWT + rotating refresh cookies and double-submit CSRF tokens, enforces workspace RBAC, manages agent identities, policies, approvals, and OAuth connections, and serves workspace-isolated audit logs.
2. **Zero-Trust Execution Gateway (`backend/app/gateway/proxy.py`, `registry.py`, `tools_db.py`, `tools_http.py`):** Single mandatory choke point (`execute_tool_request()`) invoked by REST (`POST /tools/execute`), local `stdio` MCP, and Remote Streamable HTTP MCP (`/mcp/`).
3. **MCP Adapters (`backend/app/mcp_server/server.py`, `remote.py`, `config.py`):** Translate MCP tool calls into gateway requests without ever calling tool handlers directly or trusting LLM-supplied identity parameters.
4. **Persistence Layer (`backend/app/database/models.py`, `session.py`, `db.py`, `backend/migrations/`):** Manages 11 SQLAlchemy tables across 5 Alembic revisions (`0001` through `0005`), supporting both local SQLite and pooled PostgreSQL connections.
5. **React Dashboard (`frontend/dashboard/`):** Dark-themed (`#080808` / `#A855F7`) SaaS UI guiding users through **REGISTER → CONFIGURE → CONNECT → GOVERN → MONITOR**.

### Database Schema Overview (11 Tables, Alembic `0001`–`0005`)

- **Identity & Multi-Tenancy (`0002`):** `users`, `workspaces`, `workspace_memberships`, `refresh_sessions`, `password_reset_tokens`
- **Core Gateway (`0001`–`0003`):** `tasks` (agents, SHA-256 `token_hash`, scopes, expiry, telemetry `last_used_at` / `execution_count`), `policies`, `approvals`, `audit_logs` (with `prev_hash` / `event_hash`), `notes`
- **External Integrations (`0004`–`0005`):** `workspace_integrations` (Fernet-encrypted tokens), `oauth_states` (hashed single-use OAuth state + encrypted PKCE `code_verifier`)

### Repository Directory Tree

```text
Code DNA/
├── .github/workflows/ci.yml        # GitHub Actions pipeline (backend, frontend, Docker builds)
├── backend/
│   ├── app/
│   │   ├── approvals/              # Single-use, 10-min TTL, SHA-256 arg-bound approval service
│   │   ├── audit/                  # Redacted, workspace-scoped audit event logger
│   │   ├── auth/                   # User registration, Argon2id login, JWT/refresh cookies, CSRF, RBAC
│   │   ├── database/               # SQLAlchemy 2.x models, engine pooling, audit hash-chain verification
│   │   ├── gateway/                # execute_tool_request() pipeline, tool registry, SQL & SSRF guards
│   │   ├── integrations/           # Gmail OAuth 2.0 + PKCE flow and governed read-only Gmail client
│   │   ├── mcp_server/             # Local stdio MCP server and multi-tenant Streamable HTTP (/mcp/)
│   │   ├── policy/                 # Policy models, conditions matcher, and precedence evaluator
│   │   ├── security/               # Admin key auth, Fernet encryption, sliding-window rate limiter
│   │   ├── workspaces/             # Multi-tenant workspace CRUD and member role management
│   │   └── main.py                 # FastAPI app, CORS, request size guard, REST routes, /mcp mount
│   ├── migrations/                 # Alembic environment and versions 0001 through 0005
│   ├── scripts/                    # verify_remote_mcp.py, backup_postgres.sh, e2e_demo.py
│   ├── sdk/                        # Installable Python SDK package (codedna-sdk)
│   ├── tests/                      # 16 automated pytest test suites
│   ├── Dockerfile                  # Production non-root FastAPI container
│   ├── alembic.ini                 # Alembic configuration
│   └── requirements.txt            # Backend Python dependencies
├── docs/                           # Architecture, security, migration, MCP, SDK, and AWS runbooks
├── frontend/dashboard/
│   ├── public/                     # SVG brand assets (codedna-logo.svg, codedna-symbol.svg, favicon.svg)
│   ├── src/
│   │   ├── app/                    # App root and protected React Router configuration
│   │   ├── components/             # AppShell, Sidebar, Topbar, ConnectAgentPanel, charts, primitives
│   │   ├── context/                # AuthContext (session hydration, workspace switching) & ToastContext
│   │   ├── pages/                  # Landing, Login, Signup, Overview, Agents, Policies, Approvals,
│   │   │                           # AuditLogs, Integrations, Team, Documentation, Settings
│   │   ├── services/               # Typed API client modules with automatic 401 refresh & CSRF headers
│   │   └── test/                   # Vitest + React Testing Library integration tests
│   ├── Dockerfile                  # Multi-stage Vite build -> unprivileged Nginx container
│   └── nginx.conf                  # SPA fallback and static asset caching
├── infra/terraform/                # Reference Terraform modules for AWS ECS Fargate + RDS + CloudFront
├── .env.example                    # Local / Docker Compose environment variable template
├── .env.prod.example               # Production EC2 + Caddy environment variable template
├── Caddyfile                       # Reverse proxy routing (/api/*, /mcp*, /) and automatic HTTPS
├── docker-compose.yml              # Local PostgreSQL + Backend Compose stack
└── docker-compose.prod.yml         # Production Compose stack (Postgres, Migrate, Backend, Frontend, Caddy)
```

For deep-dive architectural documents, see [docs/MULTI_TENANT_ARCHITECTURE.md](docs/MULTI_TENANT_ARCHITECTURE.md), [docs/AUTHENTICATION_DESIGN.md](docs/AUTHENTICATION_DESIGN.md), [docs/TENANT_ISOLATION_SECURITY.md](docs/TENANT_ISOLATION_SECURITY.md), and [docs/SECURITY_HARDENING.md](docs/SECURITY_HARDENING.md).

---

## 7. Security Architecture

> **Critical Gateway Boundary Principle:** CodeDNA can only authenticate, authorize, pause, or audit actions **routed through CodeDNA** (`/mcp/`, local CodeDNA `stdio` MCP, `codedna-sdk`, or `POST /tools/execute`). If an operator separately grants an AI client direct Gmail OAuth tokens, direct database credentials, or unrestricted local shell/MCP tools outside CodeDNA, those direct connections bypass CodeDNA entirely.

### Implemented Application Protections

1. **Agent Token Generation & Storage:**
   - Tokens are generated with `secrets.token_urlsafe(32)` (256 bits of entropy, 43 characters).
   - Plaintext tokens are returned **once** upon creation (`POST /tasks`) or rotation (`POST /tasks/{task_id}/rotate`). Only `SHA-256(token)` is persisted in `tasks.token_hash`, and hashes are verified using `hmac.compare_digest`.
2. **User Passwords, Sessions & CSRF:**
   - Passwords are hashed with **Argon2id** (`argon2-cffi`).
   - Browser sessions use an `HttpOnly`, `SameSite=Lax` short-lived JWT access cookie (`codedna_access`, 15-minute TTL, `HS256`) and a path-scoped (`path=/auth`) `HttpOnly` refresh cookie (`codedna_refresh`, 7-day TTL).
   - Refresh tokens are stored hashed (`SHA-256`) in `refresh_sessions` with `family_id` tracking. Reusing an already-rotated refresh token triggers **reuse detection**, revoking the entire session family.
   - All cookie-authenticated state-changing requests (`POST`, `PATCH`, `DELETE`) enforce double-submit **CSRF validation** comparing the `codedna_csrf` cookie against the `x-csrf-token` header via `hmac.compare_digest`.
3. **Multi-Tenant Workspace Isolation & RBAC:**
   - Workspace context is resolved server-side by verifying `workspace_memberships` for `(user_id, workspace_id)`.
   - Four roles are enforced via `require_workspace_roles(...)`:
     - `OWNER`: Full workspace control, member/role management, workspace rename/deletion, integrations, policies, approvals, token rotation, agents, audit logs.
     - `ADMIN`: Manage agents, token rotation, policies, approvals, and integrations; view audit logs and members.
     - `DEVELOPER`: Register and revoke agents; view agents, policies, approvals, tools, and audit logs (cannot rotate tokens, edit policies, approve requests, or manage OAuth integrations).
     - `VIEWER`: Read-only access to workspace overview, agents, policies, approvals, tools, and audit logs.
4. **Two-Stage Scope + Default-Deny Policy Enforcement:**
   - Scope check (`required_scope in task["scopes"]`) runs **before** policy evaluation. A `PolicyDecision="ALLOW"` never overrides a missing scope.
   - Policy evaluation enforces `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`. With zero matching policies, every tool request is denied (`Default deny: no matching allow policy`).
5. **Single-Use, Parameter-Bound Human Approvals:**
   - Approvals expire automatically after **10 minutes** (`APPROVAL_TTL_MINUTES = 10`).
   - Every approval stores `SHA-256(canonical_json(arguments))` (`sort_keys=True, separators=(",", ":")`).
   - Consumption acquires a row/transaction lock (`BEGIN IMMEDIATE` on SQLite, `SELECT ... FOR UPDATE` on PostgreSQL), verifies `task_id`, `tool_name`, `arguments_hash`, and `expires_at`, and atomically updates `status` from `APPROVED` to `CONSUMED`—preventing argument tampering, cross-agent use, cross-tool use, and concurrent race replay.
   - Before consuming an approval, `execute_tool_request()` **revalidates** agent credentials, revocation, expiration, scopes, and active policies (so a newly added `DENY` policy or revoked agent blocks an earlier approval).
6. **OAuth 2.0 PKCE & Fernet Credential Encryption:**
   - Gmail OAuth uses **PKCE (`S256`)** and a 256-bit single-use `state` parameter stored as a SHA-256 hash in `oauth_states` (10-minute TTL), bound server-side to `(user_id, workspace_id)` before redirecting to Google.
   - PKCE `code_verifier`, OAuth `access_token`, and OAuth `refresh_token` are encrypted at rest using **Fernet** (`CODEDNA_ENCRYPTION_KEY`). Integration APIs return only safe account metadata (`id`, `provider`, `external_account_email`, `scopes`, `status`, timestamps)—never encrypted or plaintext tokens.
7. **Remote MCP Per-Request Isolation & Transport Security:**
   - `RemoteMCPAuthMiddleware` is implemented as a **pure ASGI middleware** (avoiding Starlette `BaseHTTPMiddleware` context leakage), validating `Authorization: Bearer <AGENT_TOKEN>` or `x-codedna-token` on every HTTP request and resetting `_REMOTE_MCP_CONTEXT` (`ContextVar`) in a `finally` block.
   - DNS-rebinding protection (`TransportSecuritySettings`) is enabled on `/mcp/` with explicit `CODEDNA_MCP_ALLOWED_HOSTS` and `CODEDNA_MCP_ALLOWED_ORIGINS` allowlists (wildcard `*` entries are stripped).
8. **Audit Redaction, Request Limits & Rate Limiting:**
   - Arguments matching sensitive key markers (`token`, `password`, `secret`, `api_key`, `authorization`, `cookie`, `session`, etc.) or `Bearer ...` patterns are redacted (`[REDACTED]`) before persistence.
   - Sliding-window rate limiting (`429 Too Many Requests` + `Retry-After`) and a configurable request body cap (`CODEDNA_MAX_BODY_BYTES`, default `1048576` bytes / 1 MiB) protect API and `/mcp/` endpoints.

### Deployment-Dependent Protections

The following controls depend on your production host and environment configuration:
- **TLS / HTTPS Termination:** Enforced by Caddy (`Caddyfile`) or an AWS ALB/CloudFront distribution, paired with `CODEDNA_COOKIE_SECURE=true`.
- **Persistent `CODEDNA_JWT_SECRET`:** In local development, if `CODEDNA_JWT_SECRET` is unset, an ephemeral random secret is generated per process start; production deployments **must** set a strong persistent `CODEDNA_JWT_SECRET`.
- **In-Memory Rate Limiter Scope:** `SlidingWindowRateLimiter` is per-process in memory; multi-replica horizontal scaling requires an external shared rate-limit layer or ingress rate limiting.

---

## 8. Local Development Setup

### Prerequisites

- **Python:** 3.11 or 3.12 (3.12 recommended)
- **Node.js:** 20+ or 22 LTS (with `npm`)
- **Database:** None required for local development (uses SQLite `backend/codedna.db` automatically when `DATABASE_URL` is omitted; PostgreSQL 16 optional)

### Windows PowerShell (Step-by-Step)

```powershell
# 1. Clone the repository (replace with your repository URL if hosted)
git clone <YOUR_REPOSITORY_URL> "Code DNA"
cd "Code DNA"

# 2. Create and activate the backend Python virtual environment
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1

# 3. Install backend dependencies and editable Python SDK
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -e .\sdk

# 4. Generate local secrets and create backend\.env (never commit this file)
$adminKey = python -c "import secrets; print(secrets.token_urlsafe(32))"
$jwtSecret = python -c "import secrets; print(secrets.token_urlsafe(32))"
$fernetKey = python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"

@"
CODEDNA_ADMIN_KEY=$adminKey
CODEDNA_JWT_SECRET=$jwtSecret
CODEDNA_ENCRYPTION_KEY=$fernetKey
CODEDNA_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
CODEDNA_LOG_LEVEL=INFO
"@ | Set-Content -Path .env -Encoding UTF8

# 5. Run Alembic database migrations (creates/upgrades backend\codedna.db to head 0005)
alembic upgrade head

# 6. Start the FastAPI gateway + Remote MCP server on http://127.0.0.1:8000
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open a **second PowerShell terminal** for the React dashboard:

```powershell
cd "Code DNA\frontend\dashboard"
npm install
npm run dev
```

Verify both services are healthy:

```powershell
Invoke-RestMethod -Uri "http://127.0.0.1:8000/health"
# Expected: status = healthy, service = CodeDNA Gateway

Invoke-RestMethod -Uri "http://127.0.0.1:8000/ready"
# Expected: status = ready, database = connected
```

Open **`http://127.0.0.1:5173`** in your browser to create your first account and workspace.

### Linux / macOS (Concise Guide)

```bash
git clone <YOUR_REPOSITORY_URL> codedna && cd codedna/backend
python3 -m venv venv && source venv/bin/activate
pip install --upgrade pip && pip install -r requirements.txt && pip install -e ./sdk

cat <<EOF > .env
CODEDNA_ADMIN_KEY=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
CODEDNA_JWT_SECRET=$(python -c "import secrets; print(secrets.token_urlsafe(32))")
CODEDNA_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")
CODEDNA_CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
EOF
chmod 600 .env

alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal:

```bash
cd codedna/frontend/dashboard && npm install && npm run dev
```

---

## 9. Environment Variables Reference

> **Security Warning:** Never commit `.env` or `.env.prod` to version control. Use `.env.example` and `.env.prod.example` as templates only.

| Variable | Purpose | Required? | Example Placeholder | Secret? | Used By |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `DATABASE_URL` | SQLAlchemy database URL (`postgresql+psycopg://...` or `sqlite:///...`). Omit locally to use SQLite. | Prod: **Yes** / Dev: Optional | `postgresql+psycopg://codedna:<DB_PASSWORD>@postgres:5432/codedna` | **Yes** | Backend, Alembic |
| `CODEDNA_DB_PATH` | Custom file path for SQLite when `DATABASE_URL` is unset (defaults to `backend/codedna.db`). | Optional | `/tmp/codedna_test.db` | No | Backend (SQLite) |
| `POSTGRES_DB` | PostgreSQL database name for Docker Compose container initialization. | Compose: **Yes** | `codedna` | No | Postgres container |
| `POSTGRES_USER` | PostgreSQL username for Docker Compose container initialization. | Compose: **Yes** | `codedna` | No | Postgres container |
| `POSTGRES_PASSWORD` | PostgreSQL password for Docker Compose container initialization. | Compose: **Yes** | `<STRONG_POSTGRES_PASSWORD>` | **Yes** | Postgres container |
| `CODEDNA_ADMIN_KEY` | Platform admin key for `x-admin-key` bootstrap/admin endpoints (e.g., `/audit-logs/verify`). | **Yes** | `<32_BYTE_URLSAFE_SECRET>` | **Yes** | Backend |
| `CODEDNA_ADMIN_KEYS` | Comma-separated active admin keys for zero-downtime key rotation. | Optional | `<NEW_ADMIN_KEY>,<OLD_ADMIN_KEY>` | **Yes** | Backend |
| `CODEDNA_JWT_SECRET` | `HS256` signing key for user session access JWTs (ephemeral fallback in local dev only). | Prod: **Yes** | `<32_BYTE_URLSAFE_SECRET>` | **Yes** | Backend Auth |
| `CODEDNA_COOKIE_SECURE` | Sets `Secure` flag on `codedna_access`, `codedna_refresh`, and `codedna_csrf` cookies. | Prod: **Yes** (`true`) | `true` | No | Backend Auth |
| `CODEDNA_ENCRYPTION_KEY` | 32-byte URL-safe base64 **Fernet** key encrypting OAuth tokens and PKCE verifiers at rest. | Integrations: **Yes** | `<FERNET_BASE64_KEY>` | **Yes** | Backend Crypto / OAuth |
| `CODEDNA_CORS_ORIGINS` | Comma-separated allowed browser origins for `CORSMiddleware` (never use `*` in production). | **Yes** | `https://example.sslip.io` | No | Backend |
| `CODEDNA_MCP_ALLOWED_HOSTS` | Comma-separated Host header allowlist for `/mcp/` DNS-rebinding protection (`*` ignored). | Prod: **Yes** | `example.sslip.io` | No | Remote MCP (`/mcp/`) |
| `CODEDNA_MCP_ALLOWED_ORIGINS` | Comma-separated Origin header allowlist for `/mcp/` (`*` ignored). | Prod: **Yes** | `https://example.sslip.io` | No | Remote MCP (`/mcp/`) |
| `CODEDNA_TRUST_PROXY` | Trust `X-Forwarded-For` client IP in application rate limiter when behind a trusted proxy. | Optional (`false`) | `false` | No | Backend Rate Limiter |
| `CODEDNA_RATE_LIMIT_ENABLED` | Enable in-memory sliding-window rate limiting across REST and `/mcp/` endpoints. | Optional (`true`) | `true` | No | Backend & Remote MCP |
| `CODEDNA_RATE_LIMIT_REQUESTS` | Max requests allowed per IP/bucket within the rate-limit window. | Optional (`120`) | `120` | No | Backend & Remote MCP |
| `CODEDNA_RATE_LIMIT_WINDOW_SECONDS` | Sliding-window duration in seconds. | Optional (`60`) | `60` | No | Backend & Remote MCP |
| `CODEDNA_MAX_BODY_BYTES` | Maximum HTTP request body size in bytes (`413` returned when exceeded). | Optional (`1048576`) | `1048576` | No | Backend Middleware |
| `CODEDNA_LOG_LEVEL` | Python structured logger verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`). | Optional (`INFO`) | `INFO` | No | Backend |
| `CODEDNA_HTTP_ALLOWLIST` | Comma-separated domain allowlist for `http_fetch` (empty/disabled by default). | Optional (empty) | `api.github.com,*.example.com` | No | Gateway & MCP |
| `GOOGLE_CLIENT_ID` | Google Cloud OAuth 2.0 Web Client ID for Gmail integration. | Gmail: **Yes** | `<GOOGLE_OAUTH_CLIENT_ID>` | No | Backend Gmail OAuth |
| `GOOGLE_CLIENT_SECRET` | Google Cloud OAuth 2.0 Web Client Secret. | Gmail: **Yes** | `<GOOGLE_OAUTH_CLIENT_SECRET>` | **Yes** | Backend Gmail OAuth |
| `GOOGLE_REDIRECT_URI` | Exact registered OAuth callback URL pointing to `/integrations/gmail/callback`. | Gmail: **Yes** | `http://127.0.0.1:8000/integrations/gmail/callback` | No | Backend Gmail OAuth |
| `CODEDNA_DB_POOL_SIZE` | SQLAlchemy connection pool size (PostgreSQL mode only; default `5`). | Optional | `5` | No | Backend DB Session |
| `CODEDNA_DB_MAX_OVERFLOW` | SQLAlchemy max overflow connections (PostgreSQL mode only; default `10`). | Optional | `10` | No | Backend DB Session |
| `CODEDNA_DB_POOL_TIMEOUT` | Seconds to wait for a pooled connection (default `10`). | Optional | `10` | No | Backend DB Session |
| `CODEDNA_DB_POOL_RECYCLE` | Seconds before recycling pooled connections (default `1800`). | Optional | `1800` | No | Backend DB Session |
| `CODEDNA_DB_CONNECT_TIMEOUT` | PostgreSQL TCP connect timeout in seconds (default `5`). | Optional | `5` | No | Backend DB Session |
| `CODEDNA_TOKEN` | Operator-configured 43-char agent access token for local `stdio` MCP or verification scripts. | `stdio` MCP: **Yes** | `<AGENT_ACCESS_TOKEN>` | **Yes** | `stdio` MCP / Scripts |
| `CODEDNA_TASK_ID` | Optional agent `task_id` for `stdio` MCP (if omitted, resolved via SHA-256 token lookup). | Optional | `<TASK_UUID>` | No | `stdio` MCP |
| `CODEDNA_GATEWAY_URL` | Gateway base URL for `stdio` MCP HTTP mode (when omitted, defaults to `direct` mode). | `stdio` HTTP mode | `http://127.0.0.1:8000` | No | `stdio` MCP |
| `CODEDNA_MCP_MODE` | `stdio` MCP routing mode: `direct` (in-process gateway) or `http` (via `CodeDNAClient`). | Optional | `http` | No | `stdio` MCP |
| `CODEDNA_MCP_ENABLE_HTTP_FETCH` | Expose `http_fetch` over MCP (also requires non-empty `CODEDNA_HTTP_ALLOWLIST`). | Optional (`false`) | `false` | No | `stdio` & Remote MCP |
| `CODEDNA_TIMEOUT` | HTTP request timeout in seconds for `stdio` MCP in `http` mode (default `10.0`). | Optional | `10.0` | No | `stdio` MCP |
| `VITE_CODEDNA_API_URL` | Public backend API base URL baked into the React dashboard at Vite build time. | Prod Build: **Yes** | `https://example.sslip.io/api` | No | Frontend Build |
| `VITE_MCP_URL` | Public Remote MCP `/mcp/` URL displayed in the dashboard Connect Agent guide. | Prod Build: **Yes** | `https://example.sslip.io/mcp/` | No | Frontend Build |
| `CODEDNA_DOMAIN` | Public hostname used by `Caddyfile` for automatic Let's Encrypt TLS provisioning. | Prod Compose: **Yes** | `203.0.113.10.sslip.io` | No | Caddy container |

---

## 10. REST & MCP API Documentation

> **Authentication Conventions:**
> - **Browser Session + Workspace RBAC:** `codedna_access` cookie (or `Authorization: Bearer <USER_JWT>`), `x-workspace-id` header (optional if active workspace is encoded in JWT), and `x-csrf-token` header matching the `codedna_csrf` cookie on `POST`/`PATCH`/`DELETE`.
> - **Platform Admin:** `x-admin-key: <CODEDNA_ADMIN_KEY>` header.
> - **Agent Execution:** `x-codedna-token: <AGENT_TOKEN>` (for `POST /tools/execute`) or `Authorization: Bearer <AGENT_TOKEN>` / `x-codedna-token: <AGENT_TOKEN>` (for `/mcp/`).

### System & Health

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Service banner (`project`, `message`, `status`) | None |
| `GET` | `/health` | Container/load-balancer liveness probe | None |
| `GET` | `/ready` | Readiness probe executing `SELECT 1` (`200` ready / `503` unhealthy) | None |

### Authentication (`/auth`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/auth/register` | Create user account, auto-create default workspace (`OWNER`), set session & CSRF cookies | Public (rate-limited) |
| `POST` | `/auth/login` | Authenticate email & password, set session & CSRF cookies | Public (rate-limited) |
| `POST` | `/auth/refresh` | Rotate `codedna_refresh` cookie and issue fresh `codedna_access` JWT | Refresh Cookie + CSRF |
| `POST` | `/auth/logout` | Revoke refresh session in database and clear cookies | Cookie + CSRF |
| `GET` | `/auth/me` | Return current user profile, workspace list, `active_workspace_id`, and `csrf_token` | User Session |
| `POST` | `/auth/forgot-password` | Generate single-use 30-min password reset token (non-enumerating response) | Public (rate-limited) |
| `POST` | `/auth/reset-password` | Reset password using single-use reset `token` and `new_password` | Public (rate-limited) |

### Workspaces & Team RBAC (`/workspaces`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/workspaces` | List all workspaces the current user belongs to | User Session |
| `POST` | `/workspaces` | Create a new workspace (`OWNER`) and switch active session | User Session + CSRF |
| `POST` | `/workspaces/{workspace_id}/switch` | Switch active workspace in session cookies | Workspace Member + CSRF |
| `PATCH` | `/workspaces/{workspace_id}` | Rename workspace (`{"name": "..."}`) | Workspace `OWNER` + CSRF |
| `DELETE` | `/workspaces/{workspace_id}` | Delete workspace (`{"confirm_name": "..."}`) | Workspace `OWNER` + CSRF |
| `GET` | `/workspaces/{workspace_id}/members` | List workspace members and roles | Workspace Member |
| `POST` | `/workspaces/{workspace_id}/members` | Add an existing user by `email` and `role` | Workspace `OWNER` + CSRF |
| `PATCH` | `/workspaces/{workspace_id}/members/{target_user_id}` | Update member role (`ADMIN`, `DEVELOPER`, `VIEWER`, `OWNER`) | Workspace `OWNER` + CSRF |
| `DELETE` | `/workspaces/{workspace_id}/members/{target_user_id}` | Remove member from workspace | Workspace `OWNER` + CSRF |

### Agents / Tasks & Tool Execution (`/tasks`, `/tools`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `POST` | `/tasks` | Register agent (`name`, `description`, `scopes`, `expires_in_hours`); returns one-time `access_token` | `OWNER`, `ADMIN`, `DEVELOPER` |
| `GET` | `/tasks` | List workspace agents (`limit`, `offset`) without `token_hash` | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `GET` | `/tasks/{task_id}` | Retrieve single agent metadata and connection telemetry | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `POST` | `/tasks/{task_id}/revoke` | Permanently revoke an agent's access token | `OWNER`, `ADMIN`, `DEVELOPER` |
| `POST` | `/tasks/{task_id}/rotate` | Generate new one-time `access_token` and overwrite stored `token_hash` | `OWNER`, `ADMIN` |
| `GET` | `/tools` | List all registered gateway tools and required scopes | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `POST` | `/tools/execute` | Execute a tool (`tool_name`, `arguments`, optional `task_id`, optional `approval_id`). Returns `200` on `ALLOW` or `202` on `PENDING_APPROVAL`. | `x-codedna-token` (Agent) |

**Example — `POST /tools/execute`:**

```json
// Request (Headers: x-codedna-token: <AGENT_ACCESS_TOKEN>)
{
  "tool_name": "create_note",
  "arguments": {
    "content": "Quarterly security review completed."
  }
}

// Response (HTTP 202 Accepted when REQUIRE_APPROVAL policy matches)
{
  "decision": "PENDING_APPROVAL",
  "task_id": "6bae89ea-54f3-4ba9-b1ab-cb6ab9a0d402",
  "tool": "create_note",
  "approval_id": "8ef3c057-2698-4102-b323-4c395197cf9b",
  "status": "PENDING",
  "expires_at": "2026-12-20T11:30:00+00:00",
  "policy_id": "c4f1d2e3-1111-4222-8333-99990000aaaa",
  "reason": "Write operations require human sign-off"
}
```

### Policies (`/policies`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/policies` | List workspace policies (`enabled_only`, `limit`, `offset`) | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `POST` | `/policies` | Create policy (`name`, `task_id` or `"*"`, `tool_name` or `"*"`, `decision`, `priority`, `reason`, `conditions`) | `OWNER`, `ADMIN` |
| `GET` | `/policies/{policy_id}` | Retrieve single policy | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `PATCH` | `/policies/{policy_id}` | Update policy decision, priority, enabled state, or conditions | `OWNER`, `ADMIN` |
| `DELETE` | `/policies/{policy_id}` | Delete policy | `OWNER`, `ADMIN` |

### Approvals (`/approvals`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/approvals` | List workspace approvals (`status`, `task_id`, `limit`, `offset`) | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `GET` | `/approvals/{approval_id}` | Get approval details and redacted `arguments_preview` | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `POST` | `/approvals/{approval_id}/approve` | Transition `PENDING` approval to `APPROVED` (optional `{"decision_note": "..."}`) | `OWNER`, `ADMIN` |
| `POST` | `/approvals/{approval_id}/reject` | Transition `PENDING` approval to `REJECTED` (optional `{"decision_note": "..."}`) | `OWNER`, `ADMIN` |

### External Integrations (`/integrations`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/integrations/gmail/connect` | Create PKCE OAuth state and `302` redirect browser to Google consent page | `OWNER`, `ADMIN` |
| `GET` | `/integrations/gmail/callback` | Validate state, exchange code, encrypt tokens, upsert workspace integration | Google OAuth Callback (`state` + `code`) |
| `GET` | `/integrations` | List connected workspace integrations (safe metadata only) | `OWNER`, `ADMIN` |
| `GET` | `/integrations/{integration_id}` | Get single integration metadata | `OWNER`, `ADMIN` |
| `DELETE` | `/integrations/{integration_id}` | Disconnect integration and record `GMAIL_DISCONNECTED` audit event | `OWNER`, `ADMIN` |

### Audit Logs (`/audit-logs`) & Remote MCP (`/mcp/`)

| Method | Path | Purpose | Auth Required |
| :--- | :--- | :--- | :--- |
| `GET` | `/audit-logs` | Query workspace audit logs (`task_id`, `decision`, `tool_name`, `search`, `date_from`, `date_to`, `limit`, `offset`) | `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` |
| `GET` | `/audit-logs/verify` | Verify global SHA-256 audit hash chain integrity | Platform Admin (`x-admin-key`) |
| `POST / GET / DELETE` | `/mcp/` | Multi-tenant MCP Streamable HTTP endpoint (`stateless_http=True`, JSON-RPC `initialize`, `tools/list`, `tools/call`) | `Authorization: Bearer <AGENT_TOKEN>` or `x-codedna-token` |

---

## 11. MCP Integration Guide (stdio & Remote Streamable HTTP)

CodeDNA exposes identical governed tools across both MCP transports (`mcp==2.3.0`):

- `list_notes` (`notes:read`)
- `create_note` (`notes:write`)
- `query_database` (`db:read`)
- `gmail_list_messages` (`gmail:read`)
- `gmail_get_message` (`gmail:read`)
- `http_fetch` (`http:fetch` — registered **only** when `CODEDNA_MCP_ENABLE_HTTP_FETCH=true` **and** `CODEDNA_HTTP_ALLOWLIST` is non-empty)

Every MCP tool accepts an optional `approval_id: str | None = None` argument so an AI client can retry an operation after human approval. Neither `task_id` nor `token` is ever accepted as a tool argument.

### Option 1: Remote Streamable HTTP MCP (Recommended for Multi-Tenant Clients)

No local Python checkout is required on the AI client machine. Each agent authenticates per request against `/mcp/`.

```json
{
  "mcpServers": {
    "codedna-remote": {
      "url": "http://127.0.0.1:8000/mcp/",
      "headers": {
        "Authorization": "Bearer <YOUR_43_CHAR_AGENT_TOKEN>"
      }
    }
  }
}
```

Verify a live Remote MCP connection from PowerShell using the included verification script:

```powershell
cd "Code DNA\backend"
$env:CODEDNA_TOKEN = "<YOUR_43_CHAR_AGENT_TOKEN>"
$env:CODEDNA_MCP_URL = "http://127.0.0.1:8000/mcp/"
.\venv\Scripts\python.exe scripts/verify_remote_mcp.py
```

### Option 2: Local `stdio` MCP (Antigravity / Local Desktop Clients)

Runs `app.mcp_server` as a local subprocess bound to operator-configured environment variables. Setting `CODEDNA_GATEWAY_URL` routes calls over HTTP to the running FastAPI gateway (`mode="http"`); omitting `CODEDNA_GATEWAY_URL` runs `execute_tool_request()` in-process against the local database (`mode="direct"`).

```json
{
  "mcpServers": {
    "codedna": {
      "command": "C:/Path/To/Code DNA/backend/venv/Scripts/python.exe",
      "args": ["-m", "app.mcp_server"],
      "cwd": "C:/Path/To/Code DNA/backend",
      "env": {
        "CODEDNA_GATEWAY_URL": "http://127.0.0.1:8000",
        "CODEDNA_TASK_ID": "<YOUR_AGENT_TASK_ID>",
        "CODEDNA_TOKEN": "<YOUR_43_CHAR_AGENT_TOKEN>",
        "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false"
      }
    }
  }
}
```

See [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) for additional client details.

---

## 12. Gmail OAuth & Governed Read-Only Integration Guide

1. **Google Cloud Console Setup:**
   - Create or select a Google Cloud project and enable the **Gmail API**.
   - Configure the OAuth Consent Screen (in **Testing** mode, add your Gmail address under *Test users*).
   - Create an **OAuth 2.0 Client ID** of type **Web application**.
   - Add the exact Authorized Redirect URI:
     - Local development: `http://127.0.0.1:8000/integrations/gmail/callback`
     - Production (behind Caddy `/api/*`): `https://<YOUR_DOMAIN>/api/integrations/gmail/callback`
2. **Backend Configuration:**
   - Set `CODEDNA_ENCRYPTION_KEY` (valid 32-byte URL-safe base64 Fernet key), `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `GOOGLE_REDIRECT_URI` in `backend/.env` (or `.env.prod`).
3. **Connect Gmail in Dashboard:**
   - Sign in as workspace `OWNER` or `ADMIN`, open **Integrations**, and click **Connect Gmail** (initiates `GET /integrations/gmail/connect` with PKCE `S256` and `https://www.googleapis.com/auth/gmail.readonly openid email`).
   - Authorize read-only access in Google; CodeDNA validates the single-use `state`, exchanges the authorization code, encrypts the access and refresh tokens with Fernet, and records `GMAIL_CONNECTED` in Audit Logs.
4. **Govern Agent Access:**
   - Register an agent with the `gmail:read` scope.
   - Create policies for `gmail_list_messages` (e.g., `ALLOW`) and `gmail_get_message` (e.g., `REQUIRE_APPROVAL`).
5. **Enforced Read-Only Boundaries:**
   - `gmail_list_messages` caps `max_results` at **25** (`1..25`) and returns only `id` and `threadId` pairs (plus pagination metadata).
   - `gmail_get_message` requests Gmail `format=metadata` restricted to `From`, `To`, `Subject`, `Date`, and `snippet`. Full email bodies, attachments, sending, modifying, and deleting emails are **not** exposed.
   - Audit logs never record email bodies, snippets, or OAuth tokens.

---

## 13. Python SDK Guide

The Python SDK lives in `backend/sdk/` (`codedna-sdk`).

### Installation

```powershell
cd "Code DNA\backend"
.\venv\Scripts\pip.exe install -e .\sdk
```

### Usage Example (Agent Execution & Approval Handling)

```python
import os
from codedna import (
    CodeDNAClient,
    CodeDNAAuthenticationError,
    CodeDNAAuthorizationError,
)

with CodeDNAClient(
    base_url="http://127.0.0.1:8000",
    token=os.environ["CODEDNA_TOKEN"],
    task_id=os.environ.get("CODEDNA_TASK_ID"),  # optional; token hash resolves identity if omitted
    timeout=10.0,
) as client:
    # 1. Non-throwing connection diagnostic
    diag = client.test_connection(tool_name="list_notes")
    print("Connection status:", diag["status"])

    # 2. Execute a governed tool
    try:
        outcome = client.execute_tool("list_notes", arguments={})
        if outcome.decision == "PENDING_APPROVAL":
            print(f"Paused for human approval: approval_id={outcome.approval_id}")
        else:
            print("Allowed result:", outcome.result)
    except CodeDNAAuthenticationError as exc:
        print(f"Authentication failed ({exc.status_code}): {exc.message}")
    except CodeDNAAuthorizationError as exc:
        print(f"Blocked by gateway ({exc.status_code}): {exc.message}")
```

### Verified `CodeDNAClient` Methods

| Method | Credentials Used | Underlying Endpoint | Return Type |
| :--- | :--- | :--- | :--- |
| `execute_tool(tool_name, arguments=None, *, task_id=None, approval_id=None)` | Agent `token` (`x-codedna-token`) | `POST /tools/execute` | `ToolExecutionResult` |
| `test_connection(tool_name="list_notes", arguments=None)` | Agent `token` | `POST /tools/execute` | `dict[str, str]` (`CONNECTED`, `INVALID_CREDENTIALS`, `EXPIRED`, `REVOKED`, `MISSING_SCOPE`, `DEFAULT_DENY`, `BLOCKED`, `GATEWAY_UNAVAILABLE`) |
| `create_task(name, scopes)` | `admin_key` (`x-admin-key`) | `POST /tasks` | `TaskCreated` |
| `get_task(task_id=None)` | `admin_key` (`x-admin-key`) | `GET /tasks/{task_id}` | `TaskInfo` |
| `list_tools()` | `admin_key` (`x-admin-key`) | `GET /tools` | `list[ToolInfo]` |
| `get_audit_logs(*, limit=100, task_id=None, decision=None, tool_name=None)` | `admin_key` (`x-admin-key`) | `GET /audit-logs` | `list[AuditLogEntry]` |
| `close()` | — | Closes HTTPX connection pool | `None` |

See [docs/PYTHON_SDK.md](docs/PYTHON_SDK.md) for full exception hierarchy details.

---

## 14. Policy & Human-in-the-Loop Approval Tutorials

### Tutorial A: Allow Read-Only Notes (`ALLOW`)

Create a policy via `POST /policies` (or the **Policies** page):

```json
{
  "name": "Allow research agent to read notes",
  "task_id": "6bae89ea-54f3-4ba9-b1ab-cb6ab9a0d402",
  "tool_name": "list_notes",
  "decision": "ALLOW",
  "enabled": true,
  "priority": 100,
  "reason": "Permitted read-only access to workspace notes"
}
```

### Tutorial B: Block Specific Content (`DENY` Overrides `ALLOW`)

Because `DENY > REQUIRE_APPROVAL > ALLOW`, a `DENY` policy blocks matching calls even when a broader `ALLOW` policy exists:

```json
{
  "name": "Block confidential keyword in notes",
  "task_id": "*",
  "tool_name": "create_note",
  "decision": "DENY",
  "enabled": true,
  "priority": 10,
  "reason": "Notes containing CONFIDENTIAL are prohibited",
  "conditions": {
    "argument_contains": {
      "content": "CONFIDENTIAL"
    }
  }
}
```

### Tutorial C: Require Human Approval & Prevent Replay (`REQUIRE_APPROVAL`)

1. **Create policy:** Set `"decision": "REQUIRE_APPROVAL"` on `"tool_name": "gmail_get_message"`.
2. **Initial agent call:** Agent invokes `gmail_get_message(message_id="18f3a9b2c1d0e4f5")` without `approval_id`. Gateway returns `PENDING_APPROVAL` and `approval_id` without calling Gmail.
3. **Human review:** Workspace `OWNER` or `ADMIN` opens **Approval Center**, inspects the agent name, tool, and `arguments_preview`, and clicks **Approve** (`POST /approvals/{approval_id}/approve`).
4. **Authorized retry:** Agent calls `gmail_get_message(message_id="18f3a9b2c1d0e4f5", approval_id="<APPROVAL_UUID>")`. Gateway verifies the SHA-256 argument hash, transitions the approval to `CONSUMED`, and returns the Gmail metadata.
5. **Replay or tampering blocked:** Calling again with the same `approval_id` fails with `Approval request has already been consumed`; changing `message_id` fails with `Approval argument integrity check failed`.

---

## 15. Dashboard User Guide

The React dashboard implements a guided 5-stage customer workflow (**REGISTER → CONFIGURE → CONNECT → GOVERN → MONITOR**):

1. **Signup, Login & Workspaces (`/welcome`, `/signup`, `/login`, Sidebar Switcher):** Register an account to automatically provision your initial workspace as `OWNER`. Use the sidebar switcher to create additional workspaces or manage members under **Team & Roles** (`/team`).
2. **REGISTER & CONFIGURE (`/agents`, `/agents/:taskId`):** Click **Register Agent**, assign a descriptive name, optional expiration, and least-privilege scopes (`notes:read`, `notes:write`, `db:read`, `http:fetch`, `gmail:read`). Copy the one-time 43-character token immediately. Use **Rotate Token** (`OWNER`/`ADMIN`) to invalidate compromised credentials or **Revoke** to disable an agent permanently.
3. **CONNECT (`ConnectAgentPanel` & `/documentation`):** Copy pre-filled configuration snippets for **Remote MCP (Streamable HTTP)**, **Local stdio MCP**, **Python SDK**, or **cURL REST**, and verify agent connectivity.
4. **GOVERN (`/policies`, `/approvals`, `/integrations`):** Create starter or custom `ALLOW`, `DENY`, and `REQUIRE_APPROVAL` policies, connect workspace Gmail accounts via OAuth under **Integrations**, and approve or reject paused agent actions in **Approval Center**.
5. **MONITOR (`/`, `/audit-logs`, `/settings`):** Track active/connected agents, execution telemetry (`execution_count`, `last_used_at`), execution charts, and filterable workspace **Audit Logs**.

---

## 16. Testing & Quality Assurance

### Backend Test Suite (`pytest`)

All automated tests use isolated temporary SQLite databases (configured in `backend/tests/conftest.py`) and mocked external HTTP transports—never touching `backend/codedna.db` or live Gmail accounts.

```powershell
cd "Code DNA\backend"
.\venv\Scripts\python.exe -m compileall -q app sdk
.\venv\Scripts\python.exe -m pytest -q
```

Run focused security or integration suites:

```powershell
.\venv\Scripts\python.exe -m pytest tests/test_remote_mcp.py -q
.\venv\Scripts\python.exe -m pytest tests/test_approvals.py tests/test_day7_e2e_security_audit.py -q
.\venv\Scripts\python.exe -m pytest tests/test_gmail_oauth_phase2.py tests/test_gmail_phase3.py -q
```

*(Verified in this session: **61 passed** across 16 backend test modules.)*

### Frontend Tests & Production Build (`vitest` + `tsc` + `vite`)

```powershell
cd "Code DNA\frontend\dashboard"
npm test
npm run build
```

*(Verified in this session: **4 passed** in `src/test/dashboard.test.tsx`, and `tsc -b && vite build` exited with code `0`.)*

### Continuous Integration

`.github/workflows/ci.yml` runs on pushes and pull requests to `main`:
1. `backend`: Python 3.12 setup, `compileall`, and `pytest -q`.
2. `frontend`: Node 22 setup, `npm ci`, `npm test`, and `npm run build`.
3. `containers`: Builds `backend/Dockerfile` and `frontend/dashboard/Dockerfile`.

---

## 17. Docker & Production Deployment

> **Deployment Status Note:** The repository includes prepared Docker Compose + Caddy configurations (`docker-compose.prod.yml`, `Caddyfile`, `.env.prod.example`) for single-host deployment (such as AWS EC2) as well as reference AWS ECS/RDS/CloudFront Terraform modules (`infra/terraform/`). These are **deployment options**—no live cloud environment is provisioned automatically by this repository.

### Production Docker Compose Architecture (`docker-compose.prod.yml`)

- **`postgres` (`postgres:16-alpine`):** Persistent `codedna_pgdata` volume, `pg_isready` healthcheck, `512m` memory limit, private to `codedna_net` (`172.28.0.0/24`) with **zero host ports exposed**.
- **`migrate`:** One-shot container (`restart: "no"`) that waits for `postgres` health and runs `alembic upgrade head` before `backend` starts, preventing concurrent multi-replica migration races.
- **`backend`:** Non-root `codedna` user (`backend/Dockerfile`), waits for `migrate` (`service_completed_successfully`), trusts proxy headers **only** from `172.28.0.0/24` (`--proxy-headers --forwarded-allow-ips=172.28.0.0/24`), `/ready` healthcheck, `768m` memory limit, **no host ports exposed**.
- **`frontend`:** Multi-stage Vite build into `nginxinc/nginx-unprivileged:1.27-alpine` on internal port `8080` (`VITE_CODEDNA_API_URL` and `VITE_MCP_URL` public build args only), `128m` memory limit.
- **`caddy` (`caddy:2-alpine`):** Sole public entry point (`80:80`, `443:443`) providing automatic Let's Encrypt HTTPS:
  - `handle_path /api/*` strips `/api` and proxies to `backend:8000` (so `/api/health`, `/api/ready`, and `/api/integrations/gmail/callback` map to FastAPI's root routes).
  - `handle /mcp*` proxies `/mcp` and `/mcp/` directly to `backend:8000` without path stripping.
  - `handle` proxies all other SPA routes to `frontend:8080`.

### Startup, Shutdown & Safe PostgreSQL Backup

```bash
# 1. Copy template and populate strong secrets (never commit .env.prod)
cp .env.prod.example .env.prod && chmod 600 .env.prod

# 2. Validate configuration and launch stack
docker compose -f docker-compose.prod.yml --env-file .env.prod config -q
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build

# 3. Run compressed backup + isolated restore verification (never overwrites production DB)
bash backend/scripts/backup_postgres.sh

# 4. Graceful shutdown
docker compose -f docker-compose.prod.yml --env-file .env.prod down
```

For AWS architecture details, see [docs/AWS_ARCHITECTURE.md](docs/AWS_ARCHITECTURE.md), [docs/AWS_DEPLOYMENT_RUNBOOK.md](docs/AWS_DEPLOYMENT_RUNBOOK.md), [docs/DATABASE_MIGRATION.md](docs/DATABASE_MIGRATION.md), and [docs/RELIABILITY.md](docs/RELIABILITY.md).

---

## 18. Operational Security Checklist

- [ ] **Generate Unique Secrets:** Generate fresh cryptographic values for `POSTGRES_PASSWORD`, `CODEDNA_ADMIN_KEY`, `CODEDNA_JWT_SECRET`, and `CODEDNA_ENCRYPTION_KEY`. Store `.env.prod` with `chmod 600` or in a managed secret store.
- [ ] **Back Up `CODEDNA_ENCRYPTION_KEY` Separately:** Losing `CODEDNA_ENCRYPTION_KEY` renders all encrypted `workspace_integrations` OAuth tokens unrecoverable (requiring users to reconnect Gmail).
- [ ] **Enable Secure Cookies & HTTPS:** Set `CODEDNA_COOKIE_SECURE=true` whenever serving over HTTPS.
- [ ] **Lock Down Origin & Host Allowlists:** Set `CODEDNA_CORS_ORIGINS`, `CODEDNA_MCP_ALLOWED_HOSTS`, and `CODEDNA_MCP_ALLOWED_ORIGINS` to your exact HTTPS domain—never use wildcards.
- [ ] **Restrict Firewall / Security Group Ports:** Expose only `80/tcp` and `443/tcp` publicly (and `22/tcp` restricted to operator IPs). Never expose PostgreSQL (`5432`) or Uvicorn (`8000`) publicly.
- [ ] **Keep `http_fetch` Disabled Unless Needed:** Leave `CODEDNA_HTTP_ALLOWLIST` empty and `CODEDNA_MCP_ENABLE_HTTP_FETCH=false` unless specific outbound domains are required.
- [ ] **Schedule & Test Database Backups:** Run `backend/scripts/backup_postgres.sh` on a schedule and copy encrypted `.sql.gz` archives off-host (Docker volumes are not backups).
- [ ] **Verify Audit Chain Periodically:** Call `GET /audit-logs/verify` with `x-admin-key` to detect any out-of-band tampering with `audit_logs` records.
- [ ] **Incident Response:** On suspected agent credential compromise, immediately rotate (`POST /tasks/{task_id}/rotate`) or revoke (`POST /tasks/{task_id}/revoke`) the agent token and review `/audit-logs` for that `task_id`.

---

## 19. Troubleshooting

| Symptom / Error | Root Cause | Resolution |
| :--- | :--- | :--- |
| `ModuleNotFoundError` when starting `uvicorn` or running `pytest` | Commands were run with global Python instead of the activated `backend/venv` environment, or `pip install -r requirements.txt` was skipped. | Activate `backend/venv` (`.\venv\Scripts\Activate.ps1`) and run `pip install -r requirements.txt`. |
| `sqlite3.OperationalError: table ... already exists` during `alembic upgrade head` | Local SQLite DB was initialized by `create_all()` prior to Alembic tracking. | Inspect existing schema against `migrations/versions/0001..0005` before stamping; on a disposable dev DB, point `CODEDNA_DB_PATH` to a fresh file and run `alembic upgrade head`. |
| `401 Invalid task credentials` (SDK hints expected 43-char token) | Extra quotes/whitespace around `CODEDNA_TOKEN`, wrong token copied, or token was rotated. | Rotate the agent token in **Agent Details** (`OWNER`/`ADMIN`) and copy the new 43-character token directly. |
| `403 CSRF token validation failed` | Browser state-changing request lacked `x-csrf-token` matching `codedna_csrf` cookie, or mismatched origin/cookie domain. | Ensure `CODEDNA_CORS_ORIGINS` matches your exact frontend origin (`http://127.0.0.1:5173` vs `http://localhost:5173`). |
| `403 BLOCKED: Task does not have <scope> permission` | Agent lacks the tool's `required_scope` (checked before policies). | Register an agent with the required scope (policies cannot grant scopes an agent does not hold). |
| `403 BLOCKED by policy: Default deny: no matching allow policy` | No enabled `ALLOW` or `REQUIRE_APPROVAL` policy matches `(workspace_id, task_id, tool_name)`. | Create an `ALLOW` or `REQUIRE_APPROVAL` policy for the agent and tool in **Policies**. |
| `Approval request has already been consumed` / `Approval request has expired` | Single-use approval was replayed or exceeded its 10-minute TTL. | Invoke the tool again without `approval_id` to request a new human approval. |
| `421 Misdirected Request` (`Invalid Host header`) on `/mcp/` | Request `Host` header is not in `CODEDNA_MCP_ALLOWED_HOSTS` (defaults to `127.0.0.1:*`, `localhost:*`, `[::1]:*`). | Add your exact production hostname to `CODEDNA_MCP_ALLOWED_HOSTS` and `CODEDNA_MCP_ALLOWED_ORIGINS`. |
| `503 Google OAuth is not configured` or `CODEDNA_ENCRYPTION_KEY is not configured` | Missing `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI`, or `CODEDNA_ENCRYPTION_KEY`. | Populate all four variables in `backend/.env` and restart Uvicorn. |
| `Gmail refresh token was revoked or expired; please reconnect Gmail` | User revoked Google access or Google Testing OAuth token expired after 7 days. | Disconnect and click **Connect Gmail** again in **Integrations**. |

---

## 20. Current Limitations & Roadmap

### Current Limitations (Transparent Status)

- **Gmail Read-Only Scope Only:** Only `gmail_list_messages` and `gmail_get_message` (metadata + snippet) are implemented. Sending, replying, modifying labels, deleting messages, and downloading attachments are not implemented.
- **Email Delivery for Password Reset / Invitations:** `POST /auth/forgot-password` generates single-use hashed tokens in `password_reset_tokens`, without exposing them in API responses, and workspace member addition (`POST /workspaces/{id}/members`) attaches existing registered users by email. Outbound SMTP/SES email delivery is not yet wired.
- **Per-Process Rate Limiting:** The sliding-window rate limiter stores counters in process memory; multi-instance deployments should add shared Redis or edge rate limiting.
- **Temporary Domain OAuth Testing Cap:** Deploying with a temporary `<IP>.sslip.io` domain works in Google OAuth **Testing** mode (up to 100 listed test users); Google OAuth **Production** verification requires a custom domain you own.

### Planned Roadmap

- Additional governed SaaS integrations (Google Drive, Slack, GitHub, Linear) on top of `WorkspaceIntegrationModel` and Fernet credential storage.
- Scoped Gmail write/draft operations gated by mandatory `REQUIRE_APPROVAL` policies.
- Outbound transactional email provider (AWS SES / SMTP) for password resets and workspace invitations.
- Distributed rate limiting and real-time webhook/SSE notifications for pending human approvals.

---

## 21. Contributing & Licensing

### Contributing

1. Create a feature branch and ensure both backend and frontend checks pass locally before opening a pull request:
   - `cd backend && python -m compileall -q app sdk && pytest -q`
   - `cd frontend/dashboard && npm test && npm run build`
2. Never commit `.env`, `.env.prod`, `*.db`, `*.backup`, `*.pem`, `*.key`, or real credentials.
3. All new tools or integrations must route exclusively through `execute_tool_request()`, enforce workspace isolation, redact sensitive arguments in audit logs, and include automated tests using mocked external APIs.

### License

No open-source license file has been specified in this repository yet. Until a `LICENSE` file is added by the project maintainers, default copyright laws apply (all rights reserved).

---

## 22. Frequently Asked Questions (FAQ)

**Q: Is CodeDNA an AI agent builder?**

No. CodeDNA does not build or host LLMs or agent loops. It is a Zero-Trust security gateway and control plane that governs what tools your existing AI agents (Claude, Antigravity, custom MCP clients, or Python agents) are allowed to execute.

**Q: Does CodeDNA replace MCP?**

No. CodeDNA **implements** MCP (both local `stdio` and multi-tenant Streamable HTTP at `/mcp/` using `mcp==2.3.0`) so standard MCP clients can connect directly while CodeDNA enforces authentication, scopes, policies, approvals, and auditing behind the scenes.

**Q: Can CodeDNA work with different AI clients?**

Yes. Any client supporting MCP Streamable HTTP (`Authorization: Bearer <AGENT_TOKEN>`), local `stdio` MCP, the `codedna-sdk` Python package, or HTTPS REST (`POST /tools/execute`) can route tool calls through CodeDNA.

**Q: What happens when an agent exceeds its assigned scope?**

`execute_tool_request()` checks `required_scope in task["scopes"]` before evaluating policies. If the scope is missing, the request is immediately rejected (`403` / `BLOCKED`) and recorded as a `BLOCK` event in the workspace's Audit Logs—even if an `ALLOW` policy exists.

**Q: Can a sensitive action require human approval?**

Yes. Setting a policy decision to `REQUIRE_APPROVAL` halts execution before the tool handler runs, issues a 10-minute single-use `approval_id` cryptographically bound to the agent, tool, and SHA-256 hash of the canonical JSON arguments, and requires a workspace `OWNER` or `ADMIN` to approve it before the agent can retry and consume it once.

**Q: Can CodeDNA monitor or block actions that bypass its gateway?**

No. CodeDNA governs only tool executions routed through its gateway. To enforce governance, connect external services (such as Gmail) to CodeDNA rather than giving direct OAuth tokens or raw API keys to the AI client.

**Q: Are customer integration credentials stored in plaintext?**

No. OAuth access tokens, refresh tokens, and PKCE code verifiers are encrypted at rest using authenticated Fernet encryption (`CODEDNA_ENCRYPTION_KEY`) and are never returned in API responses or written to audit logs.

**Q: Does CodeDNA support sending or deleting emails in Gmail?**

No. The current Gmail integration requests only `https://www.googleapis.com/auth/gmail.readonly` and exposes only bounded read-only metadata/snippet tools (`gmail_list_messages` and `gmail_get_message`).
