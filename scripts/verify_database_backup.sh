#!/usr/bin/env bash
set -euo pipefail

if [[ $# -ne 1 || ! -f "$1" ]]; then
  printf 'Usage: %s BACKUP_FILE\n' "$0" >&2
  exit 2
fi

restore_database="attendance_restore_check_$(date -u +%Y%m%d%H%M%S)_$$"
docker compose exec -T postgres createdb --username=attendance "$restore_database"
docker compose exec -T postgres \
  pg_restore --exit-on-error --no-owner --no-acl --username=attendance \
  --dbname="$restore_database" < "$1"

migration_version="$(
  docker compose exec -T postgres psql --no-psqlrc --tuples-only --no-align \
    --username=attendance --dbname="$restore_database" \
    --command='SELECT version_num FROM alembic_version'
)"
if [[ -z "$migration_version" ]]; then
  printf 'Restore completed but alembic_version is empty in %s\n' "$restore_database" >&2
  exit 1
fi

printf 'Backup restored and migration version verified in database: %s\n' "$restore_database"
