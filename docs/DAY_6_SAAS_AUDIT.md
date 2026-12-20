# CodeDNA — Day 6 Multi-Tenant SaaS Security & Repository Audit

**Date:** 2026-12-18
**Scope:** Pre-implementation audit of backend models, Alembic migrations, auth dependencies, gateway pipeline, MCP/SDK, and React dashboard prior to multi-tenant SaaS transformation.

---

## 1. Existing Architecture & Endpoint Inventory

### Public / Health Endpoints
- `GET /` — Gateway metadata
- `GET /health` — Liveness probe
- `GET /ready` — Database readiness probe

### Agent Execution Endpoint (Bearer Token `x-codedna-token`)
- `POST /tools/execute` — Executes registered tools (`list_notes`, `create_note`, `query_database`, `http_fetch`) through the 9-step Zero-Trust pipeline in `backend/app/gateway/proxy.py`.

### Endpoints Currently Protected Only by `x-admin-key` (`require_admin`)
1. `GET /tasks`, `GET /tasks/{task_id}`, `POST /tasks`, `POST /tasks/{task_id}/revoke`, `POST /tasks/{task_id}/rotate`
2. `GET /tools`
3. `GET /policies`, `POST /policies`, `GET /policies/{policy_id}`, `PATCH /policies/{policy_id}`, `DELETE /policies/{policy_id}`
4. `GET /approvals`, `GET /approvals/{approval_id}`, `POST /approvals/{approval_id}/approve`, `POST /approvals/{approval_id}/reject`
5. `GET /audit-logs`, `GET /audit-logs/verify`

---

## 2. Database & Tenant Isolation Gaps

1. **No User, Workspace, or Membership Tables:** All `tasks`, `policies`, `approvals`, `audit_logs`, and `notes` are global.
2. **Global Queries Without `workspace_id`:**
   - `list_tasks()`, `get_task_public()`, `revoke_task()`, `update_task_token_hash()`
   - `list_policies()`, `get_policy()`, `update_policy()`, `delete_policy()`, `evaluate_policy()`
   - `list_approvals()`, `get_approval()`, `decide_approval()`, `verify_and_consume_approval()`
   - `get_audit_logs()`, `save_audit_log()`, `verify_audit_chain()`
   - `get_all_notes()`, `save_note()`, `query_database()`
3. **Cross-Tenant `task_id` / `approval_id` / `policy_id` Risks:**
   - A customer could pass another tenant's `task_id` to `GET /tasks/{task_id}`, `POST /tasks/{task_id}/revoke`, `GET /audit-logs?task_id=...`, or `POST /tools/execute` if not scoped to `workspace_id`.
   - `evaluate_policy()` currently loads all enabled policies globally; in multi-tenant mode it must only evaluate policies belonging to the task's `workspace_id` (plus `workspace_id IS NULL` only for legacy/platform-wide rules if explicitly configured, never another tenant's policies).
4. **Legacy Data Strategy:**
   - Existing `tasks`, `policies`, `approvals`, `audit_logs`, and `notes` in `backend/codedna.db` have no `workspace_id`.
   - **Rule:** Add `workspace_id` as **nullable** in Alembic migration `0002_multi_tenant_saas.py` so existing records are preserved without being silently assigned to any new customer. New customer-created resources always require a valid `workspace_id`.

---

## 3. Authentication & Frontend Gaps

- **Backend:** Currently has no user accounts, password hashing, refresh sessions, CSRF protection, or RBAC (`OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER`).
- **Frontend (`frontend/dashboard/`):** Currently gates the entire app behind `AdminAuthGate` asking for `CODEDNA_ADMIN_KEY` in memory. Customers need a public Landing page, Sign-up, Login, Forgot-password, Workspace Switcher, Team/Member Management, Account/Workspace Settings, and guided Agent Onboarding—without ever seeing `x-admin-key`.

---

## 4. Plan

1. **Alembic `0002_multi_tenant_saas.py` + ORM models:** `users`, `workspaces`, `workspace_memberships`, `refresh_sessions`, `password_reset_tokens`, plus nullable `workspace_id` & `description` on `tasks`, `workspace_id` on `policies`, `approvals`, `audit_logs`, `notes`.
2. **Auth (`backend/app/auth/`):** `argon2-cffi` password hashing (or `hashlib.scrypt` fallback—`argon2-cffi` preferred), PyJWT HS256 short-lived access tokens (`CODEDNA_JWT_SECRET`), HttpOnly SameSite=Lax refresh cookies with SHA-256 hashed `refresh_sessions` & rotation, CSRF double-submit token for cookie-authenticated mutations, and expiring single-use `password_reset_tokens`.
3. **Workspace & RBAC (`backend/app/workspaces/`):** `OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER` role enforcement, workspace creation/switching, member management, and safe owner-only workspace deletion.
4. **Tenant Isolation:** Every customer route resolves `(current_user, active_workspace, membership_role)` server-side and filters all DB queries by `workspace_id`. Platform `x-admin-key` remains supported for platform-level / backward-compatible automated tests.
5. **Frontend & Tests:** Update React dashboard and add comprehensive multi-tenant isolation, RBAC, and auth tests.
