# CodeDNA — Database Production Migration Guide

## 1. Dual-Database Architecture (PostgreSQL + SQLite)
- **Production (AWS RDS PostgreSQL):** Configured via `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/codedna`. Uses SQLAlchemy `QueuePool` (`pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`, `connect_timeout=5`).
- **Local Development & Isolated Tests (SQLite):** Configured via `CODEDNA_DB_PATH` (defaults to `backend/codedna.db`). Uses `NullPool` with `PRAGMA journal_mode=WAL`, `PRAGMA busy_timeout=5000`, and `PRAGMA foreign_keys=ON`.

## 2. Schema & Indexes
Defined in `backend/app/database/models.py` and `backend/migrations/versions/0001_initial_schema.py`:
- `tasks` (`task_id` PK, `token_hash` indexed, `is_revoked`, `expires_at`, `rotated_at`)
- `notes` (`id` PK, `created_at` indexed)
- `policies` (`id` PK, composite indexes `ix_policies_enabled_tool`, `ix_policies_priority_created`)
- `approvals` (`id` PK, FKs `task_id -> tasks.task_id` ON DELETE CASCADE, `policy_id -> policies.id` ON DELETE SET NULL, composite indexes `ix_approvals_status_expires`, `ix_approvals_task_created`)
- `audit_logs` (`id` PK, `prev_hash`, `event_hash` indexed, composite indexes `ix_audit_logs_task_created`, `ix_audit_logs_decision_tool`)

## 3. Running Alembic Migrations
```powershell
cd backend
# Apply migrations (idempotent)
.\venv\Scripts\alembic.exe upgrade head
```

## 4. Concurrency Guarantees
- **Approvals:** `decide_approval()` and `verify_and_consume_approval()` use `BEGIN IMMEDIATE` on SQLite and `SELECT ... FOR UPDATE` on PostgreSQL, paired with `UPDATE approvals ... WHERE status = 'APPROVED'` to guarantee single-use consumption.
- **Audit Hash Chain:** `save_audit_log()` serializes tail appends with `BEGIN IMMEDIATE` on SQLite and `pg_advisory_xact_lock(73918264)` on PostgreSQL.
