# CodeDNA — SaaS Customer Onboarding

1. **Sign Up (`/signup`):** Customer enters name, email, password, and optional workspace name. CodeDNA creates their account, personal workspace (`OWNER` role), and sets HttpOnly session cookies.
2. **Register Agent (`/agents` -> `+ Register Agent`):** Customer enters agent name, optional description, and permitted scopes (`notes:read`, `notes:write`, `db:read`, `http:fetch`).
3. **Copy One-Time Token:** CodeDNA displays the `task_id` and `access_token` once (only the SHA-256 hash is stored).
4. **Connect Agent:** Customer connects via Python SDK (`CodeDNAClient`), MCP stdio server (`CODEDNA_TASK_ID` + `CODEDNA_TOKEN`), or REST (`POST /tools/execute`).
5. **Govern & Monitor:** Customer creates policies (`/policies`), approves/rejects sensitive actions (`/approvals`), invites teammates (`/team`), and inspects audit logs (`/audit-logs`).
