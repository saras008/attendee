#!/usr/bin/env bash
set -euo pipefail

backup_dir="${BACKUP_DIR:-./backups}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output_path="$backup_dir/smart-attendance-$timestamp.dump"

umask 077
mkdir -p -- "$backup_dir"
temporary_path="$(mktemp "$backup_dir/.smart-attendance-$timestamp.XXXXXX")"
trap 'rm -f -- "$temporary_path"' EXIT

docker compose exec -T postgres \
  pg_dump --format=custom --no-owner --no-acl --username=attendance attendance \
  > "$temporary_path"
test -s "$temporary_path"
mv -- "$temporary_path" "$output_path"
trap - EXIT

printf 'Database backup created: %s\n' "$output_path"
