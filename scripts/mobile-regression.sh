#!/usr/bin/env bash
# Local checks only. No real devices, deployment or arbitrary DB target.
set -euo pipefail
cd "$(dirname "$0")/.."
case "${1:-all}" in
  unit)
    # Run without the working tree's .env, real credentials or a DB fixture.
    py="${PYTHON:-$PWD/.venv/bin/python}"
    "$py" - <<'PY'
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path.cwd()
with TemporaryDirectory(prefix="mobile-unit-") as home:
    # Some CLI tests launch scripts by relative path.
    Path(home, "scripts").symlink_to(root / "scripts", target_is_directory=True)
    env = dict(
        PATH=os.environ["PATH"], HOME=home, PYTHONPATH=str(root), APP_ENV="test",
        SECRET_KEY=secrets.token_hex(32), BOOTSTRAP_ADMIN_PASSWORD="Aa1!" + secrets.token_hex(16),
        DATABASE_URL="postgresql+asyncpg://invalid@127.0.0.1:1/attendance_test",
        REDIS_URL="redis://127.0.0.1:1/0",
    )
    modules = [
        "mobile_branding", "mobile_uat", "pilot_handoff", "pilot_metrics",
        "pilot_readiness", "pilot_rollout", "release_review", "scale_mobile",
        "scale_workers", "sync_snapshot",
    ]
    sys.exit(subprocess.run(
        [sys.executable, "-m", "unittest", *("tests.test_" + name for name in modules)],
        cwd=home, env=env,
    ).returncode)
PY
    "$py" -m unittest discover -s mobile/tool -p test_performance.py
    "$py" -m unittest discover -s mobile/scripts -p test_release_config.py
    ;;
  backend)
    scripts/test-isolated.sh tests/test_{device_proofs,device_sessions,attendance_continuity,database_backups,receipt_durability,attendance_recovery}.py \
      tests/test_shift_matrix_api.py::test_self_service_reads_only_published_days \
      tests/test_shift_matrix_api.py::test_matrix_rejects_other_site_and_stale_draft_but_allows_off \
      tests/test_guard_routes.py::test_sos_summary_retry_and_operator_lifecycle \
      tests/test_guard_routes.py::test_legacy_sos_replay_requires_all_fields_and_preserves_digest_checks
    ;;
  integration)
    scripts/test-isolated.sh 'tests/test_attendance_continuity.py::test_signed_sync[manual-False]' \
      tests/test_mobile_updates.py tests/test_mobile_uat.py tests/test_pilot_metrics.py
    ;;
  web)
    cd frontend
    npm test -- 'src/components/settings/mobile-settings.test.tsx' 'src/app/(portal)/dashboard/page.test.tsx' 'src/app/(portal)/dashboard/sos-signal.test.tsx'
    ;;
  mobile)
    cd mobile
    flutter analyze --no-pub
    flutter test --no-pub --concurrency=3 -r expanded
    ;;
  checks)
    python3 scripts/check-staging.py
    python3 scripts/check-mobile-staging.py
    python3 -m unittest discover -s tests -p test_mobile_uat.py
    ;;
  all)
    for suite in checks unit backend integration web mobile; do bash scripts/mobile-regression.sh "$suite"; done
    ;;
  *) echo "Choose all, unit, checks, backend, integration, web or mobile" >&2; exit 2 ;;
esac
