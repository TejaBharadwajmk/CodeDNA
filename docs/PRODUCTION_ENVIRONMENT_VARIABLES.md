# CodeDNA — Production Environment Variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `DATABASE_URL` | Prod | — | PostgreSQL URL (`postgresql+psycopg://user:pass@host:5432/codedna`). |
| `CODEDNA_DB_PATH` | Dev | `backend/codedna.db` | SQLite file path when `DATABASE_URL` is unset. |
| `CODEDNA_ADMIN_KEY` | Yes (or `KEYS`) | — | Primary admin key (`x-admin-key`). |
| `CODEDNA_ADMIN_KEYS` | No | — | Comma-separated active admin keys for rotation. |
| `CODEDNA_CORS_ORIGINS` | Yes | `http://localhost:5173,http://127.0.0.1:5173` | Comma-separated allowed dashboard origins. |
| `CODEDNA_TRUST_PROXY` | Behind ALB | `false` | Set `true` behind ALB so rate limiter reads `X-Forwarded-For`. |
| `CODEDNA_HTTP_ALLOWLIST` | No | empty (disabled) | Comma-separated domains permitted for `http_fetch`. |
| `CODEDNA_RATE_LIMIT_ENABLED` | No | `true` | Enable/disable sliding-window rate limiter. |
| `CODEDNA_RATE_LIMIT_REQUESTS` | No | `120` | Max requests per window per client IP. |
| `CODEDNA_RATE_LIMIT_WINDOW_SECONDS` | No | `60` | Sliding-window duration in seconds. |
| `CODEDNA_MAX_BODY_BYTES` | No | `1048576` | Max HTTP request body size (bytes). |
| `CODEDNA_DB_POOL_SIZE` | No | `5` | SQLAlchemy PostgreSQL pool size. |
| `CODEDNA_DB_MAX_OVERFLOW` | No | `10` | SQLAlchemy PostgreSQL max overflow connections. |
| `CODEDNA_LOG_LEVEL` | No | `INFO` | Structured JSON log level. |
| `VITE_CODEDNA_API_URL` | Frontend build | `http://127.0.0.1:8000` | Gateway API URL baked into Vite static bundle. |
