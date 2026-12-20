# CodeDNA — Day 7 Customer Journey Verification

- **API-Level Customer Journey (Verified via `pytest`):**
  - Customer A registers (`/auth/register`) -> receives personal workspace (`OWNER`) + HttpOnly cookies + CSRF token.
  - Customer A registers agents, creates policies, triggers approvals, views audit logs, rotates/revokes tokens, and logs out (`/auth/logout`).
  - Customer B registers separately -> sees only Customer B's empty workspace; all cross-tenant API requests (`GET`/`POST`/`PATCH`/`DELETE` on `/tasks`, `/policies`, `/approvals`, `/audit-logs`, `/workspaces`) are rejected with `403`/`404`.
- **UI Component Journey (Verified via Vitest `dashboard.test.tsx`):**
  - Unauthenticated redirect to `/welcome` (Landing), invalid login `401` handling, `/signup` -> Overview -> Agents -> Policies -> Settings navigation, one-time token display, and Approval Center decision.
- **Live Browser Automation (Playwright):** **NOT RUN** (Playwright is not installed in the local environment).
