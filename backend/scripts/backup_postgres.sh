#!/usr/bin/env bash
# Safe PostgreSQL backup and isolated restore verification for CodeDNA.
# Usage (from repository root on the EC2 host):
#   bash backend/scripts/backup_postgres.sh
#   ENV_FILE=/path/to/.env.prod bash backend/scripts/backup_postgres.sh
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env.prod}"
BACKUP_DIR="${BACKUP_DIR:-.}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
RAND_SUFFIX="$(printf '%04x%04x' "${RANDOM:-0}" "$$")"
BACKUP_FILE="${BACKUP_DIR}/codedna_backup_${TIMESTAMP}_${RAND_SUFFIX}.sql.gz"
TEST_DB="codedna_restore_test_${TIMESTAMP}_${RAND_SUFFIX}"

TEST_DB_CREATED=0
BACKUP_VERIFIED=0

dc() {
  docker compose -f "${COMPOSE_FILE}" --env-file "${ENV_FILE}" "$@"
}

cleanup() {
  local exit_code=$?
  if [[ "${TEST_DB_CREATED}" -eq 1 ]]; then
    dc exec -T postgres \
      sh -c 'dropdb --if-exists -U "$POSTGRES_USER" "$1"' _ "${TEST_DB}" >/dev/null 2>&1 || true
  fi
  if [[ "${BACKUP_VERIFIED}" -ne 1 && -f "${BACKUP_FILE}" ]]; then
    rm -f "${BACKUP_FILE}"
  fi
  exit "${exit_code}"
}
trap cleanup EXIT

if [[ ! -f "${ENV_FILE}" ]]; then
  echo "ERROR: Environment file not found: ${ENV_FILE}" >&2
  exit 1
fi

# 1. Create compressed backup using the postgres container's own env vars
if ! dc exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip > "${BACKUP_FILE}"; then
  echo "ERROR: PostgreSQL backup command failed." >&2
  exit 1
fi

# 2. Verify backup archive integrity
if ! gzip -t "${BACKUP_FILE}"; then
  echo "ERROR: Backup archive failed gzip integrity verification." >&2
  exit 1
fi

# 3. Ensure unique temporary database does not already exist (never drop pre-existing DBs)
DB_EXISTS="$(dc exec -T postgres \
  sh -c 'psql -U "$POSTGRES_USER" -d postgres -Atc "SELECT 1 FROM pg_database WHERE datname = '\''$1'\''"' _ "${TEST_DB}")"

if [[ "${DB_EXISTS}" == "1" ]]; then
  echo "ERROR: Temporary restore database already exists (${TEST_DB}); refusing to overwrite." >&2
  exit 1
fi

if ! dc exec -T postgres \
  sh -c 'createdb -U "$POSTGRES_USER" "$1"' _ "${TEST_DB}"; then
  echo "ERROR: Failed to create temporary restore database (${TEST_DB})." >&2
  exit 1
fi
TEST_DB_CREATED=1

# 4. Restore into the isolated temporary database with ON_ERROR_STOP=1
if ! gunzip -c "${BACKUP_FILE}" | dc exec -T postgres \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1"' _ "${TEST_DB}"; then
  echo "ERROR: Failed to restore backup into temporary database (${TEST_DB})." >&2
  exit 1
fi

# 5. Verify expected application tables exist in the restored database
RESTORED_TABLES="$(dc exec -T postgres \
  sh -c 'psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$1" -Atc "SELECT table_name FROM information_schema.tables WHERE table_schema = '\''public'\''"' _ "${TEST_DB}")"

REQUIRED_TABLES=(
  "alembic_version"
  "users"
  "workspaces"
  "tasks"
  "policies"
  "approvals"
  "audit_logs"
  "workspace_integrations"
)

for tbl in "${REQUIRED_TABLES[@]}"; do
  if ! printf '%s\n' "${RESTORED_TABLES}" | grep -Fxq "${tbl}"; then
    echo "ERROR: Restored database is missing required table: ${tbl}" >&2
    exit 1
  fi
done

BACKUP_VERIFIED=1
echo "Backup and restore verification succeeded: ${BACKUP_FILE}"
