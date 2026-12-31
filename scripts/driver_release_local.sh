#!/usr/bin/env bash
# Run from the repository root. Never use an existing Postgres or Redis service.
set -euo pipefail
umask 077
mode=${1:-tests}
case "$mode" in tests|rehearse) shift || true ;; *) exit 2 ;; esac
endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
[[ "$endpoint" == unix://* ]] || { echo "Use a local Docker socket." >&2; exit 1; }
pg=
cache=
cleanup() {
  if [[ -n "$cache" ]]; then docker stop "$cache" >/dev/null || echo "Redis cleanup failed" >&2; fi
  if [[ -n "$pg" ]]; then docker stop "$pg" >/dev/null; fi
}
trap cleanup EXIT
pw=$(openssl rand -hex 24)
pg=$(docker run --pull=never --rm -d -p 127.0.0.1::5432 -e POSTGRES_PASSWORD="$pw" postgis/postgis:16-3.5)
cache=$(docker run --pull=never --rm -d -p 127.0.0.1::6379 redis:7.4-alpine redis-server --requirepass "$pw")
port=$(docker port "$pg" 5432/tcp)
redis=$(docker port "$cache" 6379/tcp)
[[ "$port" == 127.0.0.1:* && "$redis" == 127.0.0.1:* ]]
for attempt in {1..60}; do
  if docker exec "$pg" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then break; fi
  sleep 1
done
export REDIS_URL="redis://:$pw@$redis/0"
export DEVICE_BINDING_REQUIRED=false DEVICE_NOTIFICATIONS_ENABLED=false DEVICE_SMTP_HOST=
export ATTENDANCE_EVIDENCE_STORAGE_BACKEND=local
export POLICY_PUSH_URL= POLICY_PUSH_TOKEN= DRIVER_DOCUMENT_KEY=
export SECRET_KEY="$(openssl rand -hex 32)" BOOTSTRAP_ADMIN_PASSWORD="Test-Only-Password-123!"
export BIOMETRIC_ENCRYPTION_KEYS_JSON='{"v1":"AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="}' BIOMETRIC_ACTIVE_KEY_VERSION=v1
new_database() {
  docker exec "$pg" createdb -U postgres "$1"
  export DATABASE_URL="postgresql+asyncpg://postgres:$pw@$port/$1"
}
if [[ "$mode" == tests ]]; then
  new_database driver_disposable
  if [[ $# == 0 ]]; then
    set -- tests/test_driver*.py tests/test_{attendance_api,policy_runtime,reports_api,device_proofs,tenant_isolation,guard_routes,cleaning_area_assignments_api,roster_api,site_clients_api,client_portal}.py
  fi
  .venv/bin/python -m pytest -q --tb=short "$@"
else
  new_database rehearsal
  .venv/bin/alembic upgrade 0071_site_shifts
  source scripts/driver_rehearsal.sh
fi
