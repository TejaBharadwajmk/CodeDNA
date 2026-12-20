# CodeDNA — Security Hardening

## 1. Admin Authentication & Key Rotation
- Supports `CODEDNA_ADMIN_KEYS` (comma-separated list of active keys) and `CODEDNA_ADMIN_KEY` for zero-downtime key rotation.
- Constant-time comparison (`hmac.compare_digest`) across all configured keys.
- Admin keys are never stored in frontend source, URLs, logs, `localStorage`, or `sessionStorage`.

## 2. Agent Token Lifecycle
- Tokens generated via `secrets.token_urlsafe(32)`, stored exclusively as SHA-256 hashes (`token_hash`).
- Optional expiration (`expires_in_hours` on `POST /tasks`) enforced at execution time (`401`).
- Zero-downtime token rotation via `POST /tasks/{task_id}/rotate` (immediately invalidates the previous token).
- Revocation (`POST /tasks/{task_id}/revoke`) enforced on every tool call.

## 3. DNS-Pinned `http_fetch` (SSRF & DNS Rebinding Mitigation)
- Disabled by default (`DEFAULT_HTTP_ALLOWLIST = ()`).
- `validate_and_resolve_outbound_url()` validates scheme (`http`/`https`), blocks internal hostnames/suffixes (`.localhost`, `.local`, `.internal`, `.arpa`), blocks IP literals, checks `CODEDNA_HTTP_ALLOWLIST`, resolves DNS, and rejects loopback/private/link-local/multicast/reserved IPs.
- `_build_pinned_request_target()` rewrites the request URL netloc to the validated `pinned_ip`, sets the `Host` header, and passes `extensions={"sni_hostname": hostname}` for HTTPS so the TCP socket connects directly to the validated IP without a second DNS lookup.
- Redirects (max 3) are revalidated and re-pinned on every hop; response size is capped at 64 KiB and timeout at 5s.

## 4. Tamper-Evident Audit Hash Chain
- Each `audit_logs` row stores `prev_hash` and `event_hash = SHA256(canonical_json({prev_hash, task_id, tool_name, decision, reason, policy_id, approval_id, arguments_preview, created_at}))`.
- `GET /audit-logs/verify` recomputes and verifies the entire chain, detecting modified fields or deleted intermediate rows.
- **Limitation:** A database administrator with full write access to RDS could rewrite the entire chain from genesis unless `head_hash` checkpoints are periodically exported to immutable external storage (e.g., S3 Object Lock).
