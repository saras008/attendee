#!/usr/bin/env bash
# A dedicated project, env file and volume namespace. No inherited app credentials.
set -euo pipefail
cd "$(dirname "$0")/.."
config="${XDG_CONFIG_HOME:-$HOME/.config}/smart-attendance/staging.env"
unset STAGING_DB_PASSWORD STAGING_REDIS_PASSWORD STAGING_ADMIN_PASSWORD STAGING_SECRET_KEY
case "${1:-}" in
  init)
    umask 077
    mkdir -p "$(dirname "$config")"
    python3 - "$config" <<'PY'
import secrets, sys
with open(sys.argv[1], 'x') as dest:
    for key in ('DB_PASSWORD', 'REDIS_PASSWORD', 'ADMIN_PASSWORD', 'SECRET_KEY'):
        print(f'STAGING_{key}={secrets.token_hex(32)}', file=dest)
PY
    exit ;;
  check) set -- config --quiet ;;
  up) set -- up -d --build --wait --wait-timeout 200 ;;
  status) set -- ps ;;
  stop) set -- stop ;;
  verify) set -- exec -T staging-api python -c '
import os, urllib.request
from urllib.parse import urlparse
db, cache = (urlparse(os.environ[k]) for k in ("DATABASE_URL", "REDIS_URL"))
assert os.environ["APP_ENV"] == "staging"
assert (db.hostname, db.path, cache.hostname) == ("staging-db", "/attendance_staging", "staging-cache")
assert os.environ["ATTENDANCE_EVIDENCE_STORAGE_BACKEND"] == "local"
assert not any(k.startswith(("FIREBASE_", "AWS_", "ATTENDANCE_EVIDENCE_S3_")) for k in os.environ)
assert urllib.request.urlopen("http://127.0.0.1:8000/health/ready",timeout=5).status == 200
print("staging: isolated database, Redis, local photo volume, readiness OK")
' ;;
  *) echo "Usage: $0 init|check|up|verify|status|stop" >&2; exit 2 ;;
esac
exec docker compose --env-file "$config" -p smart-attendance-staging -f docker-compose.mobile-staging.yml "$@"
