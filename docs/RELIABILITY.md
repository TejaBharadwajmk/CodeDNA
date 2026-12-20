# CodeDNA — Reliability, Rate Limiting & Observability

## 1. Rate Limiting
- Implemented in `backend/app/security/rate_limit.py` using a thread-safe in-memory sliding-window limiter (`429 Too Many Requests` with `Retry-After` header).
- Client IP is read from `request.client.host` by default; `X-Forwarded-For` is honored **only** when `CODEDNA_TRUST_PROXY=true` (behind ALB).
- **Scaling Note:** In-memory rate limiting is per-ECS-task. Redis was intentionally omitted for the 100–150 user target; add ElastiCache Redis only if cross-replica global rate limits become required.

## 2. Request & Database Limits
- **Request Body Size Cap:** Middleware in `main.py` enforces `CODEDNA_MAX_BODY_BYTES` (default `1048576` / 1 MiB, returning `413`).
- **Pagination:** `limit` and `offset` supported on `GET /tasks`, `GET /policies`, `GET /approvals`, and `GET /audit-logs`.
- **Database Timeouts:** `connect_timeout=5`, `pool_timeout=10`, `pool_recycle=1800` on PostgreSQL; `PRAGMA busy_timeout=5000` on SQLite; `SET LOCAL statement_timeout = '3000ms'` on `query_database`.

## 3. Health Checks & Graceful Shutdown
- `GET /health` — liveness probe.
- `GET /ready` — readiness probe executing `SELECT 1` against the active database (`503` if unreachable).
- `lifespan` disposes all SQLAlchemy connection pools cleanly on shutdown (`dispose_all_engines()`), paired with `--timeout-graceful-shutdown 15` in `uvicorn`.
- Structured JSON logs emitted to stdout for CloudWatch Logs ingestion.
