# CodeDNA — Day 4 End-to-End Security Validation Report

**Date:** 2026-12-18
**Scope:** Full-stack security audit, E2E lifecycle validation, concurrency race testing, MCP stdio subprocess verification, Python SDK live HTTP verification, and React dashboard build/test verification.

---

## 1. Architecture Tested

- **FastAPI Gateway (`backend/app/main.py`, `backend/app/gateway/proxy.py`):** 9-step Zero-Trust pipeline (`Task lookup -> Token hash verification -> Revocation check -> Tool & argument validation -> Scope check -> Policy evaluation -> Single-use approval verification -> Tool execution -> Redacted audit logging`).
- **Policy Engine (`backend/app/policy/`):** Persistent SQLite rules with strict precedence `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY`.
- **Approval Service (`backend/app/approvals/`):** 10-minute TTL, canonical SHA-256 argument binding, atomic `BEGIN IMMEDIATE` single-use consumption (`APPROVED -> CONSUMED`).
- **Tools (`backend/app/gateway/`):** `list_notes`, `create_note`, `query_database` (`sqlglot` AST validation + `PRAGMA query_only = ON`), `http_fetch` (fail-closed allowlist, SSRF/DNS/redirect/size/method guards).
- **MCP Server (`backend/app/mcp_server/`):** Official `mcp==2.3.0` server with operator-bound `CODEDNA_TOKEN` / `CODEDNA_TASK_ID` and `http_fetch` disabled by default.
- **Python SDK (`backend/sdk/codedna/`):** `CodeDNAClient` over `httpx` with typed exceptions and admin/agent separation.
- **React Dashboard (`frontend/dashboard/`):** Vite + React + TypeScript + Tailwind + TanStack Query + Recharts, with in-memory `x-admin-key` authentication.

---

## 2. Bugs Discovered & Fixed During Day 4

| Severity | Finding | Fix Applied |
| --- | --- | --- |
| **High** | `DEFAULT_HTTP_ALLOWLIST` in `tools_http.py` defaulted to `("example.com", "httpbin.org")` when `CODEDNA_HTTP_ALLOWLIST` was unset, allowing outbound requests without explicit operator opt-in. | Changed `DEFAULT_HTTP_ALLOWLIST = ()` so `http_fetch` is fail-closed unless `CODEDNA_HTTP_ALLOWLIST` is explicitly configured. |
| **Medium** | `query_database` (`tools_db.py`) did not block dangerous/fingerprinting SQLite functions (`load_extension`, `randomblob`, `zeroblob`, `sqlite_version` / `sqlglot` `CurrentVersion`, `readfile`, `writefile`). | Added `DISALLOWED_SQL_FUNCTIONS` AST check in `validate_query_database()`. |
| **Low** | `TaskCreate.name` accepted whitespace-only strings (`"   "`), and `x-codedna-token` accepted whitespace-only headers before hashing. | Added `@field_validator("name")` to reject blank names (`422`) and `.strip()` check on `x-codedna-token` (`401`). |
| **Low** | Dashboard `AuditLogs.tsx` sent local-time `YYYY-MM-DDT00:00:00` strings for `date_from`/`date_to` while backend stores UTC ISO-8601 timestamps. | Converted local date boundaries to UTC ISO-8601 (`toISOString().replace("Z", "+00:00")`) in `AuditLogs.tsx`. |

---

## 3. Verification Commands & Results

### Backend (`backend/`)
- `.\venv\Scripts\python.exe -m compileall app sdk` — **PASSED** (exit code `0`).
- `.\venv\Scripts\python.exe -m pytest -q` — **32 passed in 15.48s** (0 failed, 0 skipped), using isolated `tmp_path` SQLite databases.
  - Scenarios A–H full lifecycle (`test_day4_scenarios_a_through_h_lifecycle`)
  - Approval security & 10-thread concurrent consumption race (`test_day4_scenario_g_approval_security_and_concurrency_race`: 1 `ALLOW`, 9 `BLOCKED`)
  - SQLite function/CTE hardening & blank input guards (`test_day4_sql_hardening_and_blank_input_guards`)
  - Real `stdio` subprocess MCP test (`test_day4_mcp_stdio_subprocess_auth_scope_and_revocation` + `test_mcp_stdio_subprocess_end_to_end`)
  - Live Uvicorn TCP + `CodeDNAClient` SDK test (`test_day4_live_uvicorn_python_sdk_integration`)
- `.\venv\Scripts\python.exe scripts\e2e_demo.py` — **PASSED** (all 16 E2E checks verified).
- Development database `backend/codedna.db` — **Untouched**.

### Frontend (`frontend/dashboard/`)
- `npm test` (Vitest + Testing Library) — **5 passed (5)** (auth rejection, empty states & navigation, agent creation, policy creation, approval decision).
- `npm run build` (`tsc -b && vite build`) — **PASSED** (TypeScript strict check + Vite production bundle).

---

## 4. Verification Coverage Classification

- **Verified Functionality:**
  - All backend API routes, admin auth (`require_admin`), agent token hashing & one-time display, revocation enforcement, scope-before-policy ordering, `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY` precedence, single-use canonical-hash approvals, 10-thread concurrent approval race protection, `query_database` SQLite AST restrictions, `http_fetch` fail-closed allowlist & SSRF protections, audit log redaction & filtering, real `stdio` MCP subprocess, live Uvicorn + Python SDK, and React dashboard TypeScript build + Vitest component suite.
- **Partially Verified Functionality:**
  - React dashboard UI flows were verified via Vitest with mocked `fetch` responses (`dashboard.test.tsx`) rather than an automated headless browser (Playwright) clicking against a live running server.
- **Known Security Limitations (MVP vs. Production):**
  - **DNS Rebinding Window (`http_fetch`):** DNS is validated before `httpx.Client.stream` connects rather than pinning the socket to the resolved IP.
  - **Single Static Admin Key:** `CODEDNA_ADMIN_KEY` is a shared secret without per-admin RBAC or rotation.
  - **In-Memory Admin Session:** Refreshing the dashboard clears `adminKey` from React memory.
  - **Audit Log Tamper-Evidence:** SQLite rows are not cryptographically hash-chained.
