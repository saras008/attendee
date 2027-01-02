#!/usr/bin/env bash
# Invoked only by manual_verify.py on a fresh, local disposable VM.
set -euo pipefail
[[ ${ATTENDANCE_DISPOSABLE_VM:-} == 1 && ! -e /etc/smart-attendance ]] || exit 2
echo '1/6 backend'
docker pull postgis/postgis:16-3.4
docker pull postgis/postgis:16-3.5
docker pull redis:7.4-alpine
python scripts/check-staging.py --startup
python scripts/check-mobile-staging.py --startup
python scripts/test_staging_startup.py
python -m unittest scripts.test_mobile_kit
bash scripts/test-isolated.sh --manual-backend

echo '2/6 frontend'
(
  cd frontend
  npm ci
  npm run lint
  npx tsc --noEmit
  npx vitest run
  npx playwright install chromium
  npm run build
)
python -m unittest scripts.test_kit_browser

echo '3/6 mobile'
python -m unittest scripts.test_mobile_api_contract
python -m scripts.mobile_api_contract
python scripts/check-mobile-staging.py
(
  cd mobile
  flutter pub get --enforce-lockfile
  dart run build_runner build --delete-conflicting-outputs
  flutter analyze
  flutter test
  flutter test --no-pub tool/pilot_segments_test.dart tool/pilot_vault_test.dart
  options=(--debug --no-pub --dart-define=APP_ENV=staging --dart-define=API_BASE_URL=https://staging.example.test/api/v1)
  flutter build apk "${options[@]}"
  STAGING_FCM_GOOGLE_APP_ID=1:123456789012:android:0000000000000000 \
    STAGING_FCM_GOOGLE_API_KEY=synthetic-invalid STAGING_FCM_PROJECT_ID=synthetic-sample \
    STAGING_FCM_GCM_DEFAULTSENDERID=123456789012 \
    flutter build apk "${options[@]}" --dart-define=DEVICE_PROOFS_ENABLED=true --dart-define=ENABLE_FCM=true
)
(cd tools/crash_staging && flutter pub get --enforce-lockfile && flutter analyze --no-pub && flutter test --no-pub)

echo '4/6 security'
bash scripts/scan_dependencies.sh

echo '5/6 recovery'
python -m unittest tests.test_release_review tests.test_mobile_uat tests.test_pilot_readiness \
  tests.test_pilot_handoff tests.test_pilot_rollout tests.test_rollout_input tests.test_pilot_metrics \
  tests.test_scale_mobile tests.test_scale_workers
docker build -t attendance-api:manual-test .
python -m scripts.database_roles_drill
python -m scripts.drill_receipt_tls
bash scripts/test-isolated.sh --rollback-drill
bash scripts/test-isolated.sh --recovery-drill
python -m scripts.drill_receipt_tls --cluster
sh scripts/test-cluster-redis.sh
sh scripts/test-cluster-redis.sh --32cpu128gb
python -m scripts.drill_cluster_failover
sh scripts/test-cluster-lb.sh

echo '6/6 staging'
bash scripts/test-isolated.sh tests/test_attendance_api.py::test_enrolled_employee_checks_in_without_biometric_when_feature_disabled \
  tests/test_guard_routes.py::test_sos_summary_retry_and_operator_lifecycle \
  tests/test_tenant_isolation.py::test_hr_admin_cannot_create_employee_in_other_organization \
  tests/test_release_features.py tests/test_published_shift_slots.py::test_migration_preserves_legacy_off_and_refuses_lossy_downgrade \
  tests/test_device_migration.py::test_deadline_and_verified_rollback
bash scripts/test-isolated.sh --outage-drill
bash scripts/staging-smoke.sh
