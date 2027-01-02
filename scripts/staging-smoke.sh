#!/usr/bin/env bash
# Only on disposable workers. No connection to an existing stack.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] ||
  [[ ${ATTENDANCE_DISPOSABLE_VM:-} == 1 && ! -e /etc/smart-attendance ]] || exit 2
umask 077
unset STAGE_DB_PASSWORD STAGE_REDIS_PASSWORD STAGE_ADMIN_PASSWORD STAGE_SECRET_KEY STAGE_BFF_KEY
tmp=$(mktemp -d)
project="smoke-$(openssl rand -hex 16)"
python scripts/staging-config.py "$tmp/stage.env"
stack=(docker compose --env-file "$tmp/stage.env" -p "$project" -f docker-compose.dashboard-staging.yml)
cleanup() {
  unlink "$tmp/stage.env" || true
  rmdir "$tmp" || true
}
trap cleanup EXIT
existing=$("${stack[@]}" ps -aq)
[[ -z "$existing" ]] || exit 1
trap '"${stack[@]}" down -v || true; cleanup' EXIT
"${stack[@]}" up --build --wait --wait-timeout 240
"${stack[@]}" exec -T stage-api alembic current --check-heads
"${stack[@]}" exec -T stage-api curl -fsS http://127.0.0.1:8000/health/ready >/dev/null
# Only the synthetic project created here may be disrupted. Each critical
# dependency must make readiness fail without taking liveness down.
for dependency in stage-cache stage-replica; do
  "${stack[@]}" stop -t 10 "$dependency"
  status=$("${stack[@]}" exec -T stage-api curl --max-time 6 -so /dev/null -w '%{http_code}' http://127.0.0.1:8000/health/ready)
  [[ "$status" == 503 ]] || exit 1
  "${stack[@]}" exec -T stage-api curl --max-time 6 -fsS http://127.0.0.1:8000/health/live >/dev/null
  "${stack[@]}" start "$dependency"
  "${stack[@]}" exec -T stage-api curl --retry 20 --retry-delay 2 --max-time 6 -fsS http://127.0.0.1:8000/health/ready >/dev/null
  echo "Synthetic $dependency outage and recovery confirmed"
done
curl --retry 12 --retry-connrefused --retry-delay 2 -fsS http://127.0.0.1:3390/login >/dev/null
(cd frontend &&
PLAYWRIGHT_BASE_URL=http://127.0.0.1:3390 npx playwright test)
