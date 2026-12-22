#!/usr/bin/env bash
set -uo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_path="${BACKUP_STATE_PATH:-$root/backups/health.json}"
status="ok"
db_path=""
evidence_path=""

if db_path="$(bash "$root/scripts/backup_database.sh" | tail -n 1 | awk '{print $NF}')"; then
  :
else
  status="failed"
fi

if evidence_path="$(bash "$root/scripts/backup_evidence.sh" | tail -n 1 | awk '{print $NF}')"; then
  :
else
  status="failed"
fi

checked_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
python3 - "$state_path" "$checked_at" "$status" "$db_path" "$evidence_path" <<'PY'
import json
import sys
from pathlib import Path

path, checked_at, status, db_path, evidence_path = sys.argv[1:6]
target = Path(path)
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(
    json.dumps(
        {
            "checked_at": checked_at,
            "status": status,
            "database": db_path,
            "evidence": evidence_path,
        }
    ),
    encoding="utf-8",
)
PY

printf 'Backup cycle status: %s\n' "$status"
[ "$status" = "ok" ] || exit 1
