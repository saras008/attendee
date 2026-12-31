#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
state_path="${BACKUP_STATE_PATH:-$root/backups/health.json}"
max_hours="${BACKUP_MAX_AGE_HOURS:-26}"

python3 - "$state_path" "$max_hours" <<'PY'
import json
import math, os
import sys
from datetime import datetime, timezone
from pathlib import Path

state_path, max_hours = sys.argv[1], float(sys.argv[2])
try:
    payload = json.loads(Path(state_path).read_text(encoding="utf-8"))
    checked_at = datetime.fromisoformat(payload["checked_at"].replace("Z", "+00:00"))
except Exception as exc:
    raise SystemExit(f"Backup state unavailable: {exc}")

if checked_at.utcoffset() is None or not math.isfinite(max_hours) or max_hours <= 0:
    raise SystemExit("Invalid backup time or limit")
if os.getenv("APP_ENV", "").strip().lower() in {"production", "prod"}:
    max_hours = min(max_hours, 26)
    if payload.get("verified") != ["base", "config", "database", "objects", "wal"]:
        raise SystemExit("Incomplete backup")
age_hours = (datetime.now(timezone.utc) - checked_at).total_seconds() / 3600
if payload.get("status") != "ok":
    raise SystemExit("Last backup cycle reported failure")
if not 0 <= age_hours <= max_hours:
    raise SystemExit(f"Last backup is {age_hours:.1f}h old (max {max_hours:.0f}h)")

print(f"Backup healthy: {age_hours:.1f}h old")
PY
