# CodeDNA — Production Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `CODEDNA_DOMAIN` | EC2 Prod | — | Public domain or `<EC2_IP>.sslip.io` used by `Caddyfile` for HTTPS. |
| `POSTGRES_DB` | Compose | — | PostgreSQL database name. |
| `POSTGRES_USER` | Compose | — | PostgreSQL username. |
| `POSTGRES_PASSWORD` | Compose | — | Strong PostgreSQL password (secret). |
| `DATABASE_URL` | Prod | — | PostgreSQL URL (`postgresql+psycopg://user:pass@postgres:5432/codedna`). |
| `CODEDNA_DB_PATH` | Dev | `backend/codedna.db` | SQLite file path when `DATABASE_URL` is unset. |
| `CODEDNA_ADMIN_KEY` | Yes (or `KEYS`) | — | Primary admin key (`x-admin-key`). |
| `CODEDNA_ADMIN_KEYS` | No | — | Comma-separated active admin keys for rotation. |
| `CODEDNA_JWT_SECRET` | **Prod** | Ephemeral (SQLite only) | `HS256` session JWT signing secret; backend fails fast in PostgreSQL mode if unset. |
| `CODEDNA_COOKIE_SECURE` | **Prod (`true`)** | `false` | Sets `Secure` cookie flag; requires HTTPS termination (Caddy / ALB). |
| `CODEDNA_ENCRYPTION_KEY` | Integrations | — | 32-byte URL-safe base64 Fernet key encrypting OAuth tokens at rest. |
| `CODEDNA_CORS_ORIGINS` | Yes | `http://localhost:5173,http://127.0.0.1:5173` | Explicit allowed browser origins (no wildcards in production). |
| `CODEDNA_MCP_ALLOWED_HOSTS` | Prod | `127.0.0.1:*,localhost:*,[::1]:*` | Explicit Host header allowlist for `/mcp/` DNS-rebinding protection. |
| `CODEDNA_MCP_ALLOWED_ORIGINS` | Prod | `http://127.0.0.1:*,http://localhost:*,http://[::1]:*` | Explicit Origin header allowlist for `/mcp/`. |
| `CODEDNA_TRUST_PROXY` | No | `false` | Keep `false` when Uvicorn uses `--forwarded-allow-ips=172.28.0.0/24`. |
| `CODEDNA_HTTP_ALLOWLIST` | No | empty (disabled) | Comma-separated domains permitted for `http_fetch`. |
| `CODEDNA_RATE_LIMIT_ENABLED` | No | `true` | Enable/disable sliding-window rate limiter. |
| `CODEDNA_RATE_LIMIT_REQUESTS` | No | Per-endpoint | General API cap; `auth_*` endpoints never exceed their tighter defaults (`15`–`30`). |
| `CODEDNA_RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Sliding-window duration in seconds. |
| `CODEDNA_MAX_BODY_BYTES` | No | `1048576` | Max HTTP request body size (bytes). |
| `CODEDNA_LOG_LEVEL` | No | `INFO` | Structured JSON log level. |
| `GOOGLE_CLIENT_ID` | Gmail | — | Google Cloud OAuth 2.0 Web Client ID. |
| `GOOGLE_CLIENT_SECRET` | Gmail | — | Google Cloud OAuth 2.0 Web Client Secret. |
| `GOOGLE_REDIRECT_URI` | Gmail | — | Exact OAuth callback URL (`https://<DOMAIN>/api/integrations/gmail/callback`). |
| `VITE_CODEDNA_API_URL` | Frontend build | `http://127.0.0.1:8000` | Public gateway API URL baked into Vite static bundle (`https://<DOMAIN>/api`). |
| `VITE_MCP_URL` | Frontend build | `${baseUrl}/mcp/` | Public Remote MCP URL baked into Vite static bundle (`https://<DOMAIN>/mcp/`). |
