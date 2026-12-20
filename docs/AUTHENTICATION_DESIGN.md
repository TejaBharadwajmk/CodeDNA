# CodeDNA — Authentication & Session Design

- **Password Hashing:** Argon2id (`argon2-cffi`) with per-password random salts. Plaintext passwords are never stored or logged.
- **Access Tokens:** Short-lived (15 min) HS256 JWTs (`codedna_access` HttpOnly, SameSite=Lax cookie) signed with `CODEDNA_JWT_SECRET`.
- **Refresh Sessions:** 7-day opaque tokens stored as SHA-256 hashes in `refresh_sessions` (`codedna_refresh` HttpOnly cookie, scoped to `/auth`).
- **Refresh Token Rotation & Reuse Detection:** Every `/auth/refresh` revokes the used refresh token and issues a new one in the same `family_id`. Reusing a previously rotated token revokes the entire session family.
- **CSRF Protection:** Double-submit `codedna_csrf` cookie + `x-csrf-token` header verified on all cookie-authenticated `POST`/`PATCH`/`DELETE` requests.
- **Password Reset:** `/auth/forgot-password` generates a 30-minute single-use SHA-256 hashed token in `password_reset_tokens`; `/auth/reset-password` consumes it and revokes all active refresh sessions.
- **Google OAuth:** Deferred to next milestone (requires OAuth client secret + verified email linking).
