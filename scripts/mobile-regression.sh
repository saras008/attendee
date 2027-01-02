#!/usr/bin/env bash
# Local checks only. No real devices, deployment or arbitrary DB target.
set -euo pipefail
cd "$(dirname "$0")/.."
# Parse the suite before starting long builds so edits cannot splice new
# commands into an in-flight regression. Isolate cd and exported state per run.
isolated_mobile_tests() {
  bash -c "$(cat scripts/test-isolated.sh)" scripts/test-isolated.sh "$@"
}

run_mobile_suite() (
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
        "mobile_branding", "mobile_uat", "pilot_handoff", "pilot_metrics", "pilot_feed",
        "pilot_readiness", "pilot_rollout", "rollout_input", "pilot_staging", "release_review", "scale_mobile",
        "scale_workers", "compare_sync", "sync_snapshot", "face_plan",
    ]
    sys.exit(subprocess.run(
        [sys.executable, "-m", "unittest", *("tests.test_" + name for name in modules),
         "scripts.test_pilot_feed", "scripts.test_pilot_receive"],
        cwd=home, env=env,
    ).returncode)
PY
    "$py" -m unittest discover -s mobile/tool -p test_performance.py
    "$py" -m unittest discover -s mobile/scripts -p test_release_config.py
    "$py" -m unittest discover -s mobile/scripts -p test_release_diagnostics.py
    "$py" -m unittest discover -s mobile/scripts -p test_crash_symbols.py
    ;;
  backend)
    isolated_mobile_tests tests/test_{device_proofs,device_sessions,attendance_continuity,sync_lookup,database_backups,receipt_durability,attendance_recovery}.py \
      tests/test_shift_matrix_api.py::test_self_service_reads_only_published_days \
      tests/test_shift_matrix_api.py::test_matrix_rejects_other_site_and_stale_draft_but_allows_off \
      tests/test_guard_routes.py::test_sos_summary_retry_and_operator_lifecycle \
      tests/test_guard_routes.py::test_legacy_sos_replay_requires_all_fields_and_preserves_digest_checks
    ;;
  boundaries)
    isolated_mobile_tests --show-capture=no \
      tests/test_{security,session_isolation,tenant_isolation}.py \
      tests/test_{mobile_config,mobile_push,mobile_role_transfer}.py \
      tests/test_{sync_media_service,sync_presign_api,sync_timestamp_compatibility}.py
    ;;
  passkey)
    isolated_mobile_tests --passkey-browser https://staging.attendance.test
    ;;
  roles)
    # R1–R5 use server-authorized participants. Also check scoped admin recovery with MFA.
    isolated_mobile_tests --show-capture=no -v \
      tests/test_guard_routes.py::test_night_patrol_uses_snapshot_and_safe_finalize_preview \
      tests/test_guard_routes.py::test_checkpoint_scan_photo_is_persisted_with_storage_metadata \
      tests/test_roster_api.py::test_handover_requires_incoming_acceptance_and_shows_active_visitors \
      tests/test_cleaning_area_assignments_api.py::test_checklist_and_issue_photos_are_stored_with_metadata \
      tests/test_cleaning_area_assignments_api.py::test_shared_floor_packages_keep_progress_and_contributors_after_replacement \
      tests/test_driver_offline.py::test_signed_driver_trip \
      tests/test_driver_offline.py::test_conflicting_offline_evidence \
      tests/test_driver_offline.py::test_expired_and_revoked_permit \
      tests/test_shift_matrix_api.py::test_self_service_reads_only_published_days \
      tests/test_leave_api.py::test_employee_cannot_approve_own_request_and_can_cancel_pending \
      tests/test_leave_api.py::test_supervisor_decides_only_for_direct_reports \
      tests/test_device_replacements.py::test_lost_recovery_requires_scoped_mfa \
      tests/test_mobile_role_transfer.py::test_manager_change_during_review \
      tests/test_attendance_continuity.py::test_emergency_requires_independent_review
    ;;
  integration)
    isolated_mobile_tests 'tests/test_attendance_continuity.py::test_signed_sync[manual-False]' \
      tests/test_bootstrap_login.py tests/test_mobile_health.py tests/test_mobile_updates.py \
      tests/test_mobile_uat.py tests/test_pilot_metrics.py tests/test_pilot_sources.py
    ;;
  web)
    "${PYTHON:-$PWD/.venv/bin/python}" -m unittest scripts.test_kit_browser
    cd frontend
    npm test -- 'src/app/api/auth/login' 'src/lib/auth/csrf.test.ts' 'src/app/(auth)/login' \
      'src/components/settings/mobile-health.test.tsx' 'src/components/settings/mobile-settings.test.tsx' \
      'src/app/(portal)/dashboard/page.test.tsx' 'src/app/(portal)/dashboard/sos-signal.test.tsx'
    ;;
  deployment)
    # Render synthetic Compose inputs in an empty directory, never start services.
    root="$PWD"
    scratch=$(mktemp -d)
    trap 'rm -rf -- "$scratch"' EXIT
    cp tests/test_production_compose.py "$scratch/"
    cd "$scratch"
    run_deployment_test() {
      env -i PATH="$PATH" HOME="$HOME" PYTHONPATH="$root" APP_ENV=test \
        DATABASE_URL=postgresql+asyncpg://invalid@127.0.0.1:1/attendance_test \
        REDIS_URL=redis://127.0.0.1:1/0 SECRET_KEY="$(openssl rand -hex 32)" \
        BOOTSTRAP_ADMIN_PASSWORD="$(openssl rand -hex 32)" \
        "$root/.venv/bin/python" "$@"
    }
    run_deployment_test -m unittest tests.test_deployment_identity tests.test_receipt_stack scripts.test_deployment_kit
    run_deployment_test -m pytest --noconftest --show-capture=no --tb=short -q -rs test_production_compose.py
    ;;
  crash)
    cd tools/crash_staging
    flutter pub get --offline --enforce-lockfile
    flutter analyze --no-pub
    flutter test --no-pub -r expanded
    ;;
  mobile)
    "${PYTHON:-$PWD/.venv/bin/python}" -m unittest scripts.test_pilot_history_contract
    cd mobile
    flutter analyze --no-pub
    flutter test --no-pub tool/pilot_segments_test.dart tool/pilot_vault_test.dart -r expanded
    flutter test --no-pub --concurrency=3 -r expanded
    ;;
  checks)
    "${PYTHON:-$PWD/.venv/bin/python}" scripts/check-staging.py --startup
    "${PYTHON:-$PWD/.venv/bin/python}" scripts/check-mobile-staging.py --startup
    "${PYTHON:-$PWD/.venv/bin/python}" scripts/test_staging_startup.py
    "${PYTHON:-$PWD/.venv/bin/python}" -m unittest tests.test_mobile_uat scripts.test_mobile_kit scripts.test_mobile_api_contract
    "${PYTHON:-$PWD/.venv/bin/python}" -m scripts.mobile_api_contract
    ;;
  all)
    for suite in checks unit backend integration boundaries roles passkey web mobile crash deployment; do run_mobile_suite "$suite"; done
    ;;
  *) echo "Choose all, unit, checks, backend, integration, boundaries, roles, passkey, web, mobile, crash or deployment" >&2; exit 2 ;;
esac
)

# Return without reading any trailing bytes if this file changes during a long run.
run_mobile_suite "$@"; exit $?
