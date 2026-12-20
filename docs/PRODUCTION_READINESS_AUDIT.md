# CodeDNA — Production Readiness Audit

**Date:** 2026-12-18
**Scope:** Full-repository architectural, database, security, reliability, and deployment audit prior to Day 5 production hardening.

---

## 1. Current Architecture Inventory

| Layer | Current Implementation | Status |
| --- | --- | --- |
| **API Gateway** | FastAPI (`backend/app/main.py`) + Uvicorn, 9-step Zero-Trust pipeline in `backend/app/gateway/proxy.py` | MVP complete; needs rate limiting, body size caps, structured JSON logging, readiness probe |
| **Database Layer** | Raw `sqlite3` (`backend/app/database/db.py`), local file `backend/codedna.db`, WAL mode + `busy_timeout=5000` | **Production blocker:** No PostgreSQL support, no SQLAlchemy ORM, no Alembic migrations, no connection pooling |
| **Identity & Auth** | Agent SHA-256 hashed bearer tokens (`x-codedna-token`), revocation enforced; single static `CODEDNA_ADMIN_KEY` (`x-admin-key`) | Needs admin key rotation (`CODEDNA_ADMIN_KEYS`), rate limiting on auth failures, agent token rotation/expiration support |
| **Policy Engine** | Persistent SQLite rules (`backend/app/policy/`), deterministic `DENY > REQUIRE_APPROVAL > ALLOW > DEFAULT DENY` | Production-viable logic; needs SQLAlchemy persistence + indexed lookup |
| **Approval Workflow** | 10-minute TTL, canonical SHA-256 argument binding, `BEGIN IMMEDIATE` single-use consumption (`backend/app/approvals/service.py`) | Needs PostgreSQL-compatible row locking (`SELECT ... FOR UPDATE`) for concurrent consumption under RDS |
| **Audit Logging** | Append-only inserts with secret redaction (`backend/app/audit/logger.py`), filterable via `GET /audit-logs` | Needs cryptographic hash chain (`prev_hash`, `event_hash`) + chain verification CLI/endpoint |
| **Tools** | `list_notes`, `create_note`, `query_database` (`sqlglot` + `PRAGMA query_only`), `http_fetch` (fail-closed allowlist) | `http_fetch` has a DNS rebinding window between `socket.getaddrinfo()` and `httpx.Client.stream()`; `query_database` needs PostgreSQL read-only transaction support |
| **Integrations** | Official `mcp==2.3.0` stdio server (`backend/app/mcp_server/`), `httpx` Python SDK (`backend/sdk/codedna/`) | Ready for MVP; MCP operator-bound credentials verified via subprocess tests |
| **Frontend** | React 18 + Vite + TypeScript + Tailwind + TanStack Query + Recharts (`frontend/dashboard/`) | Production-buildable static bundle (`dist/`); ready for S3 + CloudFront hosting |
| **Deployment & CI/CD** | No Dockerfiles, no `docker-compose.yml`, no `.env.example`, no `.gitignore`, no `infra/`, no GitHub Actions | **Production blocker:** Must be created for repeatable builds and AWS deployment |

---

## 2. Security Gaps Identified

1. **DNS Rebinding Window in `http_fetch` (Medium):** `validate_outbound_url()` resolves DNS via `socket.getaddrinfo()` and checks private/loopback/reserved IPs, but `httpx.Client.stream()` performs a second OS DNS lookup when opening the TCP socket. A short-TTL malicious DNS record could switch to a private IP between validation and connection.
2. **Static Single Admin Key Without Rotation (Medium):** `CODEDNA_ADMIN_KEY` supports only a single secret string, making zero-downtime key rotation impossible.
3. **No Rate Limiting or Request Size Limits (Medium):** Sensitive endpoints (`/tools/execute`, `/tasks`, `/approvals/*/approve`, admin auth) have no rate limiting or maximum payload size guard, leaving the gateway exposed to brute-force and memory exhaustion.
4. **No Tamper-Evident Audit Chain (Low-Medium):** Audit logs are plain SQLite rows without cryptographic hash chaining or sequence verification.
5. **No Agent Token Expiration or Rotation (Low-Medium):** Agent tokens remain valid indefinitely until explicitly revoked.
6. **Missing `.gitignore` & Secret Hygiene Guardrails (Medium):** Repository lacks `.gitignore` excluding `.env`, `*.db`, `venv/`, `node_modules/`, and build outputs.

---

## 3. Scalability Bottlenecks

- **Single-Writer SQLite:** SQLite serializes all writes across the entire database file and cannot be shared safely across multiple ECS Fargate tasks.
- **Unindexed Queries:** `tasks.token_hash`, `policies(enabled, tool_name)`, `approvals(status, expires_at)`, and `audit_logs(task_id, decision, tool_name, created_at)` lack explicit database indexes.
- **Unbounded List Endpoints:** `GET /tasks`, `GET /policies`, `GET /approvals`, and `GET /audit-logs` need consistent `limit`/`offset` pagination for growing datasets.

---

## 4. Database Migration Requirements

- Introduce **SQLAlchemy 2.x** ORM models (`Task`, `Note`, `Policy`, `Approval`, `AuditLog`) supporting both `DATABASE_URL` (PostgreSQL `postgresql+psycopg://...`) and SQLite (`sqlite:///...` or `CODEDNA_DB_PATH`).
- Introduce **Alembic** migrations with idempotent schema creation, proper foreign keys (`approvals.task_id -> tasks.task_id`, `approvals.policy_id -> policies.id`, etc. where compatible), and composite indexes.
- Preserve `backend/codedna.db` untouched and keep SQLite working seamlessly for local dev and isolated `pytest` runs.
- Use `SELECT ... FOR UPDATE` on PostgreSQL and `BEGIN IMMEDIATE` / atomic conditional `UPDATE ... WHERE status = 'APPROVED'` on SQLite for concurrent approval consumption.

---

## 5. AWS Deployment Requirements

- Containerize backend (`backend/Dockerfile`, non-root user, health check, graceful shutdown) and frontend (`frontend/dashboard/Dockerfile` for local/container preview + static build for S3/CloudFront).
- Provision private-subnet **RDS PostgreSQL**, **ECS Fargate** behind an **ALB** with HTTPS/ACM, **Secrets Manager** for `DATABASE_URL` and `CODEDNA_ADMIN_KEY`, **CloudWatch Logs** for structured JSON logs, and **S3 + CloudFront** for the React dashboard.
- Keep infrastructure modular and reviewable in `infra/` (Terraform) without creating billable AWS resources automatically.

---

## 6. Prioritized Day 5 Remediation Plan

1. **Phase 2:** Document target AWS architecture (`docs/AWS_ARCHITECTURE.md`).
2. **Phase 3:** Migrate DB layer to SQLAlchemy + Alembic with PostgreSQL + SQLite dual support and preserve all 32+ tests (`docs/DATABASE_MIGRATION.md`).
3. **Phase 4:** Harden admin key rotation, agent token expiry/rotation, DNS-pinned `http_fetch`, and tamper-evident SHA-256 audit hash chain (`docs/SECURITY_HARDENING.md`).
4. **Phase 5:** Add configurable rate limiting, request body size caps, pagination, structured JSON logging, and `/ready` DB health check (`docs/RELIABILITY.md`).
5. **Phase 6–8:** Add Dockerfiles, `docker-compose.yml`, `.env.example`, `.gitignore`, Terraform `infra/`, and `.github/workflows/ci.yml`.
6. **Phase 9–10:** Run full backend, frontend, security, and container verification suites and publish final reports.
