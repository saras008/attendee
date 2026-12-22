#!/usr/bin/env bash
set -euo pipefail

backup_dir="${BACKUP_DIR:-./backups}"
engine="${BACKUP_ENGINE:-podman}"
volume="${EVIDENCE_VOLUME:-attendance_evidence_data}"
timestamp="$(date -u +%Y%m%dT%H%M%SZ)"
output_name="attendance-evidence-$timestamp.tar.gz"

umask 077
mkdir -p -- "$backup_dir"
backup_abs="$(cd "$backup_dir" && pwd -P)"

"$engine" run --rm \
  -v "$volume:/data:ro" \
  -v "$backup_abs:/backups" \
  alpine:3.20 \
  tar czf "/backups/$output_name" -C /data .

printf 'Evidence backup created: %s/%s\n' "$backup_abs" "$output_name"
