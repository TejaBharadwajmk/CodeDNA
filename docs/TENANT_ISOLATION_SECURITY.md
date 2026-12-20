# CodeDNA — Tenant Isolation Security

1. **Server-Side Context Resolution:** Every customer-facing endpoint uses `require_workspace_roles(...)` (`backend/app/auth/dependencies.py`) to verify the authenticated user's `workspace_memberships` row for the active workspace.
2. **Untrusted Client Headers:** If a client supplies `x-workspace-id` for a workspace they do not belong to, `resolve_actor_context()` immediately rejects with `403`.
3. **Database-Level Scoping:** All reads, updates, deletes, and policy evaluations filter by `workspace_id == ctx.workspace_id`. Cross-tenant lookups return `404` without disclosing resource existence.
4. **Gateway Execution Isolation:** `execute_tool_request()` resolves `workspace_id = task["workspace_id"]` from the authenticated agent token and evaluates only policies belonging to that `workspace_id`.
5. **Platform Admin Separation:** `CODEDNA_ADMIN_KEY` / `CODEDNA_ADMIN_KEYS` is reserved strictly for platform-level operations and never required by SaaS customers.
