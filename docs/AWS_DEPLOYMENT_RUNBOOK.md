# CodeDNA — AWS EC2 Beta Deployment Runbook

**Status:** Configuration is prepared for review and **has not been provisioned or deployed to AWS**.

## 1. Architecture Overview (EC2 Beta Target)
- **Compute:** Single AWS EC2 `t3.small` (2 vCPU, 2 GiB RAM, `20 GiB gp3` EBS) in `ap-south-1` (Mumbai) running Docker Engine + Docker Compose v2.
- **Reverse Proxy & TLS:** Caddy 2 (`Caddyfile`) exposing ports `80` and `443` only, terminating Let's Encrypt HTTPS for `<EC2_PUBLIC_IP>.sslip.io` (or custom domain) with `Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy`.
- **Database:** Private PostgreSQL 16 container (`postgres:16-alpine`) on internal bridge network `codedna_net` (`172.28.0.0/24`) with persistent volume `codedna_pgdata` and **no public host port**.
- **Migrations:** One-shot `migrate` service executes `alembic upgrade head` after PostgreSQL is healthy and before `backend` starts.
- **Backend & Frontend:** Non-root FastAPI gateway (`backend:8000`, trusting proxy headers only from `172.28.0.0/24`) and unprivileged Nginx React SPA (`frontend:8080`), neither exposing host ports.

*(Alternative reference Terraform templates for ECS Fargate + RDS + S3/CloudFront are stored in `infra/terraform/`.)*

## 2. Security Group & Host Prerequisites
- Inbound EC2 Security Group rules: `22/tcp` (operator IP only), `80/tcp` (`0.0.0.0/0` for ACME HTTP-01 & redirect), `443/tcp` (`0.0.0.0/0` HTTPS). Never open `5432` or `8000`.
- On `t3.small` (2 GiB RAM), create a `2G` swapfile before running `docker compose ... up -d --build`.

## 3. Environment Configuration (`.env.prod`)
Copy `.env.prod.example` to `.env.prod` (`chmod 600 .env.prod`) and populate unique secrets:
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_URL`
- `CODEDNA_ADMIN_KEY`, `CODEDNA_JWT_SECRET` (required in PostgreSQL mode), `CODEDNA_ENCRYPTION_KEY` (32-byte Fernet key), `CODEDNA_COOKIE_SECURE=true` (requires HTTPS)
- `CODEDNA_CORS_ORIGINS=https://<EC2_PUBLIC_IP>.sslip.io`
- `CODEDNA_MCP_ALLOWED_HOSTS=<EC2_PUBLIC_IP>.sslip.io`, `CODEDNA_MCP_ALLOWED_ORIGINS=https://<EC2_PUBLIC_IP>.sslip.io`
- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI=https://<EC2_PUBLIC_IP>.sslip.io/api/integrations/gmail/callback`
- `VITE_CODEDNA_API_URL=https://<EC2_PUBLIC_IP>.sslip.io/api`, `VITE_MCP_URL=https://<EC2_PUBLIC_IP>.sslip.io/mcp/`

## 4. Validate & Launch Stack
```bash
docker compose -f docker-compose.prod.yml --env-file .env.prod config -q
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
```

## 5. Backup & Isolated Restore Verification
Docker volumes are persistent storage, not backups. Run:
```bash
bash backend/scripts/backup_postgres.sh
```
This dumps `codedna` to a timestamped `.sql.gz` file, verifies `gzip -t`, restores into a temporary `codedna_restore_test` database without touching production, verifies tables, and drops `codedna_restore_test`. Copy `.sql.gz` archives off-host to S3 or encrypted storage.

## 6. Rollback Procedure
- **Application:** Check out previous Git tag and run `docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build`.
- **Database:** Restore a verified `.sql.gz` archive into a clean database or roll forward with a corrective Alembic migration.
