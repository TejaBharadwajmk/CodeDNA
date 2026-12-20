#!/usr/bin/env bash
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
BACKUP_FILE="codedna_backup_$(date +%F_%H%M%S).sql.gz"
TEST_DB="codedna_restore_test"

# 1. Create compressed backup using the postgres container's own env vars
docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "${BACKUP_FILE}"

# 2. Verify backup archive integrity
gzip -t "${BACKUP_FILE}"

# 3. Restore into a separate empty test database (never overwrites production)
docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  sh -c 'dropdb --if-exists -U "$POSTGRES_USER" "$1" && createdb -U "$POSTGRES_USER" "$1"' _ "${TEST_DB}"

gunzip -c "${BACKUP_FILE}" | docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" "$1"' _ "${TEST_DB}"

# 4. Verify restored tables and drop test database
docker compose -f "${COMPOSE_FILE}" exec -T postgres \
  sh -c 'psql -U "$POSTGRES_USER" -d "$1" -c "\dt" && dropdb -U "$POSTGRES_USER" "$1"' _ "${TEST_DB}"

echo "Backup and restore verification succeeded: ${BACKUP_FILE}"
