# CodeDNA — Multi-Tenant SaaS Architecture

## 1. Tenancy Model
CodeDNA uses **workspace-scoped shared-schema multi-tenancy**:
- **Users (`users`)** authenticate via email/password and can belong to multiple **Workspaces (`workspaces`)** via **`workspace_memberships`** (`OWNER`, `ADMIN`, `DEVELOPER`, `VIEWER`).
- Every customer-owned resource (`tasks`, `policies`, `approvals`, `audit_logs`, `notes`) carries a `workspace_id` foreign key.
- Legacy MVP records created prior to Day 6 retain `workspace_id = NULL` and are never silently assigned to new customers.

## 2. Role-Based Access Control (RBAC)
| Capability | OWNER | ADMIN | DEVELOPER | VIEWER |
| --- | --- | --- | --- | --- |
| View agents, policies, approvals, audit logs | Yes | Yes | Yes | Yes |
| Register, rotate, revoke agents | Yes | Yes | Yes | No |
| Create/update/delete policies | Yes | Yes | No | No |
| Approve/reject human approval requests | Yes | Yes | No | No |
| Manage workspace members & settings | Yes | No | No | No |
| Delete workspace | Yes | No | No | No |
