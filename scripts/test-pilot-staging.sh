#!/usr/bin/env bash
# Synthetic data only. Verify the Dart-to-Python contract without a server.
set -euo pipefail
cd "$(dirname "$0")/.."
work=$(mktemp -d)
trap 'rm -f "$work/sample.json"; rmdir "$work"' EXIT
(
  cd mobile
  PILOT_SYNTHETIC_DIRECTORY="$work" flutter test --no-pub -r expanded test/core/sync/pilot_staging_test.dart
)
"${PYTHON:-.venv/bin/python}" - "$work/sample.json" <<'PY'
import json
import sys
from pathlib import Path

from app.services.pilot_metrics import Export
from scripts.pilot_metrics import DEMO_ORG, synthetic
from scripts.pilot_staging import StagingSample, compare

base = synthetic()
group = base["cohorts"][0]
group.update(receipts=group["receipts"][:1], sessions=0, measured=0, crashed_sessions=0, submissions=[])
for channel in ("diagnostics", "client"):
    del group["reported"][channel]
sample = StagingSample.model_validate_json(Path(sys.argv[1]).read_bytes())
report = compare(Export.model_validate_json(json.dumps(base)), sample, DEMO_ORG)
result = report["measurements"]
if not (report["hold"] and result["reasons"] == ["crash_free"]
        and result["coverage"]["count"] == 2 and result["coverage"]["total"] == 3
        and result["delivery"]["percent"] == 100 and result["sync"]["p95_ms"] == 60000):
    raise SystemExit("Unexpected staging results")
print(json.dumps(report, indent=2))
PY
