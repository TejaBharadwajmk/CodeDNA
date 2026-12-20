# CodeDNA — Day 7 Database & Migration Verification

- **Alembic `0001_initial_schema` -> `0002_multi_tenant_saas`:** Verified via `test_day7_alembic_upgrade_from_0001_preserves_legacy_data` on an isolated temporary SQLite database. Pre-existing `tasks` and `notes` rows are preserved intact with `workspace_id = NULL` and are never silently assigned to new customers.
- **Idempotency:** Verified `alembic upgrade head` can be executed repeatedly without error.
- **Development Database:** `backend/codedna.db` was never modified or reset during Day 7 testing.
- **PostgreSQL:** Not executed locally (no local PostgreSQL instance); schema, foreign keys, and indexes are defined in `0001_initial_schema.py` and `0002_multi_tenant_saas.py`.
