# CodeDNA — Day 7 Security Findings

## 1. Defect Discovered & Fixed During Day 7
- **[CRITICAL — FIXED] Cross-Tenant `notes` & `query_database` Data Leak:**
  - *Finding:* `save_note()`, `get_all_notes()`, and `query_database()` did not filter `notes` by `workspace_id`, allowing Tenant B's agent to read Tenant A's notes.
  - *Fix:* Scoped `save_note` and `get_all_notes` by `workspace_id`, updated `proxy.py` to pass `workspace_id` to `list_notes`, `create_note`, and `query_database`, and injected a parameterized `WHERE workspace_id = :codedna_ws_id` filter via `sqlglot` AST in `tools_db.py`. Verified by `test_day7_cross_tenant_notes_sql_and_workspace_attacks`.

## 2. Remaining Security Limitations
- **[MEDIUM] Outbound Email Delivery Not Implemented:** `password_reset_tokens` and `email_verified` are persisted in the database, but no SMTP/AWS SES sender is wired yet.
- **[MEDIUM] Live PostgreSQL Row-Locking (`SELECT ... FOR UPDATE`) Not Executed Locally:** Verified on SQLite `BEGIN IMMEDIATE`; PostgreSQL behavior must be verified in staging/Docker CI.
- **[LOW] In-Memory Rate Limiter:** Per-process sliding window; sufficient for single/small replica internal testing, requires Redis if strict global limits across many replicas are needed.
