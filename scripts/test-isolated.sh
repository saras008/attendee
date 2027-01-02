#!/usr/bin/env bash
# Only provision a new, local, tmpfs-backed PostGIS. Never accept an existing target.
set -euo pipefail
cd "$(dirname "$0")/.."
py="${PYTHON:-$PWD/.venv/bin/python}"
test -x "$py"
concurrent=0
unset MOBILE_SYNC_HTTP MOBILE_HTTP_FIRST
if [[ "${1:-}" == "--mobile-sync-http-through" ]]; then
  [[ $# == 2 && "$2" =~ ^(5000|10000)$ ]] || exit 2
  "$py" -m scripts.scale_mobile --qualify-http "$2"
  export MOBILE_SYNC_HTTP="$2"
  set -- tests/test_mobile_sync_http.py -s --show-capture=no
fi
if [[ "${1:-}" == "--mobile-sync-http" ]]; then
  [[ $# == 2 || ( $# == 3 && "$2" == 50 && "${3:-}" == "--first-pass" ) ]] || exit 2
  if [[ $# == 3 ]]; then export MOBILE_HTTP_FIRST=1; fi
  case "${2:-}" in
    50|1000) export MOBILE_SYNC_HTTP="$2" ;;
    *) echo "Expected 50 or 1000 registered accounts" >&2; exit 2 ;;
  esac
  set -- tests/test_mobile_sync_http.py -s --show-capture=no
fi
unset CAPACITY_TIERS
if [[ "${1:-}" == "--tiered-1000" ]]; then
  case "${2:-direct}" in
    direct|idle|pgbouncer|redis|compact|tuned|wide|lb|lb6|lb8|native|native6) export CAPACITY_TIERS="${2:-direct}" ;;
    *) echo "Expected direct, idle, pgbouncer, redis, compact, tuned, wide, lb, lb6, lb8, native or native6" >&2; exit 2 ;;
  esac
  set -- --cluster-1000
fi
if [[ "${1:-}" == "--concurrent-1000" || "${1:-}" == "--cluster-1000" ]]; then
  concurrent=1
  if [[ "$1" == "--cluster-1000" ]]; then concurrent=2; fi
  set -- tests/test_concurrent_capacity.py -s --show-capture=no
fi
mixed=0
if [[ "${1:-}" == "--mixed-capacity" ]]; then
  mixed=1
  set -- tests/test_mixed_capacity.py -s
fi
export MIXED_CAPACITY_DRILL=$mixed
unset PASSKEY_TEST_ORIGIN PASSKEY_TEST_CACHE PASSKEY_RESTORE_CID PASSKEY_RESTORE_PORT PASSKEY_RESTORE_MARKER
restore_passkey=0
if [[ "${1:-}" == "--passkey-browser" || "${1:-}" == "--passkey-restore" ]]; then
  [[ "${2:-}" =~ ^https://[a-z0-9.-]+$ ]] || { echo "Expected HTTPS origin only" >&2; exit 2; }
  export PASSKEY_TEST_ORIGIN="$2"
  export PASSKEY_TEST_CACHE="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/.cache/ms-playwright}"
  if [[ "$(uname)" == Darwin && -z "${PLAYWRIGHT_BROWSERS_PATH:-}" ]]; then
    export PASSKEY_TEST_CACHE="$HOME/Library/Caches/ms-playwright"
  fi
  if [[ "$1" == "--passkey-restore" ]]; then
    restore_passkey=1
    set -- tests/test_web_passkey_browser.py --show-capture=no -s
  else
    set -- tests/test_web_passkey_browser.py tests/test_web_security.py --show-capture=no
  fi
fi
drill=0
ports=()
unset CAPACITY_POOL RECOVERY_COPY RECOVERY_DRILL PILOT_CAPACITY SCALE_ACCOUNTS FIRST_PASS
if [[ "${1:-}" == "--scale-capacity" ]]; then
  case "${2:-}" in
    1000|5000|10000) export SCALE_ACCOUNTS="$2" ;;
    *) echo "Expected 1000, 5000 or 10000 registered users" >&2; exit 2 ;;
  esac
  case "${3:-}" in
    --first-pass) export FIRST_PASS=1 ;;
    --cluster-pool) export CAPACITY_POOL=1 ;;
    "") ;;
    *) echo "Unknown scheduling option" >&2; exit 2 ;;
  esac
  set -- --pilot-capacity
fi
if [[ "${1:-}" == "--pilot-capacity" ]]; then
  export PILOT_CAPACITY=1
  set -- tests/test_pilot_capacity.py -s
fi
if [[ "${1:-}" == "--recovery-copy-drill" ]]; then
  export RECOVERY_COPY=1
  set -- --recovery-drill
fi
if [[ "${1:-}" == "--recovery-drill" ]]; then export RECOVERY_DRILL=1; fi
if [[ "${1:-}" == "--receipt-drill" || -n "${RECOVERY_DRILL:-}" ]]; then
  drill=1
  ports=(-p 127.0.0.1::5433)
  set -- tests/test_guard_routes.py::test_sos_receipt_after_standby_timeout
fi
db_image=postgis/postgis:16-3.5
if [[ "${1:-}" == --manual-backend ]]; then
  [[ ${ATTENDANCE_DISPOSABLE_VM:-} == 1 && ! -e /etc/smart-attendance ]] || exit 2
  db_image=postgis/postgis:16-3.4
fi
if [[ "${CAPACITY_TIERS:-}" == native* ]]; then
  db_image=attendance-capacity-postgis:16
  command -v haproxy >/dev/null || { echo "Local HAProxy required" >&2; exit 2; }
  arch=$(docker info --format '{{.Architecture}}')
  case "$arch" in
    aarch64|arm64) arch=arm64 ;;
    x86_64|amd64) arch=amd64 ;;
    *) echo "Unsupported Docker architecture" >&2; exit 2 ;;
  esac
  for image in "$db_image" redis:7.4-alpine; do
    [[ "$(docker image inspect --format '{{.Architecture}}' "$image")" == "$arch" ]] || {
      echo "Missing native image for $image" >&2; exit 2;
    }
  done
  case "$(uname -m):$arch" in
    arm64:arm64|aarch64:arm64|x86_64:amd64) ;;
    *) echo "Host and Docker architectures differ" >&2; exit 2 ;;
  esac
fi
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
marker="$(openssl rand -hex 16)"
cid=$(docker run --rm -d --pull=never --tmpfs /var/lib/postgresql/data:rw \
  ${ports[@]+"${ports[@]}"} -p 127.0.0.1::5432 -e POSTGRES_PASSWORD -e POSTGRES_DB=attendance_test "$db_image")
unset OUTAGE_REDIS_PORT
redis_cid=""
cleanup_disposable_dependencies() {
  if [[ -n "${PASSKEY_RESTORE_CID:-}" ]]; then docker stop "$PASSKEY_RESTORE_CID" >/dev/null || true; fi
  if [[ -n "$redis_cid" ]]; then docker stop "$redis_cid" >/dev/null || true; fi
  docker stop "$cid" >/dev/null
}
trap cleanup_disposable_dependencies EXIT
if [[ -n "${MOBILE_SYNC_HTTP:-}" || "${1:-}" == "--outage-drill" || "${1:-}" == "--redis-burst" || "${CAPACITY_TIERS:-}" =~ ^(redis|compact|tuned|wide|lb|lb6|lb8|native|native6)$ ]]; then
  redis_cid=$(docker run --rm -d --pull=never --tmpfs /data:rw -p 127.0.0.1::6379 redis:7.4-alpine)
  OUTAGE_REDIS_PORT=$(docker port "$redis_cid" 6379/tcp | sed -n 's/^127.0.0.1://p')
  [[ "$OUTAGE_REDIS_PORT" =~ ^[0-9]+$ && "$OUTAGE_REDIS_PORT" != 6379 ]]
  export OUTAGE_REDIS_PORT
  if [[ "$1" == "--redis-burst" ]]; then
    set -- tests/test_cluster_redis.py -s
  elif [[ "$1" == "--outage-drill" ]]; then
    set -- tests/test_priority_queues.py tests/test_health.py tests/test_guard_routes.py::test_sos_receipt_after_standby_timeout tests/test_mobile_push.py tests/test_driver_offline.py::test_mock_push_delivery tests/test_policy_workflow.py::test_archive_and_expiry_reminder_once --show-capture=no
  fi
fi
port=$(docker port "$cid" 5432/tcp | sed -n 's/^127.0.0.1://p')
[[ "$port" =~ ^[0-9]+$ && "$port" != 5432 ]]
for i in {1..60}; do
  if docker exec "$cid" pg_isready -h 127.0.0.1 -U postgres -d attendance_test >/dev/null; then break; fi
  sleep 1
done
docker exec "$cid" psql -v ON_ERROR_STOP=1 -U postgres -d attendance_test \
  -c "COMMENT ON DATABASE attendance_test IS 'disposable:$marker'" >/dev/null
if [[ "${1:-}" == --manual-backend ]]; then
  export APP_ENV=test RATE_LIMIT_ENABLED=false FIXTURE_DB_MARKER="$marker"
  export DATABASE_URL="postgresql+asyncpg://postgres:$POSTGRES_PASSWORD@127.0.0.1:$port/attendance_test"
  export REDIS_URL=redis://127.0.0.1:1/0
  SECRET_KEY=$(openssl rand -hex 32)
  BOOTSTRAP_ADMIN_PASSWORD=$(openssl rand -hex 32)
  export SECRET_KEY BOOTSTRAP_ADMIN_PASSWORD
  "$py" -m alembic upgrade head
  "$py" -m alembic current --check-heads
  "$py" -m pytest -q --tb=short -p no:randomly
  exit 0
fi
if [[ "$restore_passkey" == 1 ]]; then
  PASSKEY_RESTORE_CID=$(docker run --rm -d --pull=never --tmpfs /var/lib/postgresql/data:rw \
    -p 127.0.0.1::5432 -e POSTGRES_PASSWORD -e POSTGRES_DB=postgres "$db_image")
  PASSKEY_RESTORE_PORT=$(docker port "$PASSKEY_RESTORE_CID" 5432/tcp | sed -n 's/^127.0.0.1://p')
  [[ "$PASSKEY_RESTORE_PORT" =~ ^[0-9]+$ && "$PASSKEY_RESTORE_PORT" != 5432 && "$PASSKEY_RESTORE_PORT" != "$port" ]]
  PASSKEY_RESTORE_MARKER=$(openssl rand -hex 16)
  for i in {1..60}; do
    if docker exec "$PASSKEY_RESTORE_CID" pg_isready -h 127.0.0.1 -U postgres -d postgres >/dev/null; then break; fi
    sleep 1
  done
  # The image initializes tiger in POSTGRES_DB. Restore into a new template0 DB.
  docker exec -u postgres "$PASSKEY_RESTORE_CID" createdb -T template0 attendance_test
  docker exec "$PASSKEY_RESTORE_CID" psql -v ON_ERROR_STOP=1 -U postgres -d attendance_test \
    -c "COMMENT ON DATABASE attendance_test IS 'disposable:$PASSKEY_RESTORE_MARKER'" >/dev/null
  export PASSKEY_RESTORE_CID PASSKEY_RESTORE_PORT PASSKEY_RESTORE_MARKER
fi
# Run outside the project .env. Use only synthetic configuration.
if [[ "$drill" == 1 ]]; then
  export DRILL_CONTAINER="$cid"
  replica_port=$(docker port "$cid" 5433/tcp | sed -n 's/^127.0.0.1://p')
  [[ "$replica_port" =~ ^[0-9]+$ && "$replica_port" != 5432 ]]
  export DRILL_PORT="$replica_port"
  docker exec -u postgres "$cid" pg_basebackup -D /tmp/standby -c fast -X stream -C -S receipt_drill -R
  docker exec -u postgres "$cid" sh -ec '
    printf "primary_conninfo = \047host=/var/run/postgresql application_name=receipt_drill user=postgres\047\n" >> /tmp/standby/postgresql.auto.conf
    pg_ctl -D /tmp/standby -o "-p 5433 -c listen_addresses=*" -l /tmp/replica.log -w start'
else
  unset DRILL_CONTAINER
fi
if [[ "${CAPACITY_TIERS:-}" == native* ]]; then
  version=$(docker exec "$cid" psql -XAtw -U postgres -d attendance_test -c 'SELECT version()')
  case "$arch:$version" in
    arm64:PostgreSQL\ 16.*aarch64*|amd64:PostgreSQL\ 16.*x86_64*) ;;
    *) echo "PostgreSQL binary is not native" >&2; exit 2 ;;
  esac
  echo "Native local drill $arch $version"
fi
export CAPACITY_HTTP="$concurrent" CAPACITY_CID="$cid"
export FIXTURE_DB_MARKER="$marker" FIXTURE_PORT="$port"
"$py" - "$@" <<'PYTHON'
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

with tempfile.TemporaryDirectory(prefix="attendance-fixture-") as work:
    for folder in ("app", "tests", "migrations"):
        shutil.copytree(folder, Path(work, folder), ignore=shutil.ignore_patterns(".env*", "__pycache__"))
    Path(work, "scripts").mkdir(exist_ok=True)
    for helper in ("provision_security.py", "pilot_feed.py", "pilot_metrics.py", "pilot_staging.py", "mobile_uat.py", "release_review.py", "scale_mobile.py",
                   "pilot_readiness.py", "pilot_rollout.py", "check_receipt_stack.py",
                   "drill_receipt_tls.py", "production_compose.py", "manual_verify.py", "check_cluster_promotion.py",
                   "compare_sync.py", "staging_capacity.py", "test-isolated.sh",
                   "check_native_postgres.py", "check_cluster_capacity.py"):
        shutil.copy(Path("scripts", helper), Path(work, "scripts"))
    shutil.copy("alembic.ini", work)
    shutil.copy("pyproject.toml", work)
    # Compose config tests use synthetic inputs. Keep the fixture HOME private,
    # including on hosts where Docker discovers Compose only in ~/.docker.
    plugin = Path(".docker/cli-plugins/docker-compose")
    source_plugin = Path.home() / plugin
    if source_plugin.is_file() and os.access(source_plugin, os.X_OK):
        Path(work, plugin.parent).mkdir(parents=True)
        Path(work, plugin).symlink_to(source_plugin.resolve(strict=True))
    for overlay in ("docker-compose.yml", "docker-compose.prod.yml",
                    "docker-compose.primary-tls.yml", "docker-compose.alert-relay.yml"):
        shutil.copy(overlay, work)
    workflow = Path(".github/workflows/ci.yml")
    Path(work, workflow.parent).mkdir(parents=True, exist_ok=True)
    shutil.copy(workflow, Path(work, workflow))
    renderer = Path("docker/seaweedfs/render_s3_config.py")
    Path(work, renderer.parent).mkdir(parents=True)
    shutil.copy(renderer, Path(work, renderer))
    for source in [*Path(".").glob("docker-compose.cluster*.yml"), Path("docker/cluster-check.py"),
                   Path("docker/receipt.sh"), Path("docker/cluster-pgbouncer.sh"),
                   *Path("docker").glob("cluster-*.env.example")]:
        shutil.copy(source, Path(work, source))
    port, password = os.environ["FIXTURE_PORT"], os.environ["POSTGRES_PASSWORD"]
    env = dict(
        HOME=work, PATH=os.environ["PATH"], APP_ENV="test", FIXTURE_DB_MARKER=os.environ["FIXTURE_DB_MARKER"],
        DATABASE_URL=f"postgresql+asyncpg://postgres:{password}@127.0.0.1:{port}/attendance_test",
        REDIS_URL="redis://127.0.0.1:1/0",
    )
    if os.getenv("PASSKEY_TEST_ORIGIN"):
        target = Path(work, "frontend")
        source = Path("src/lib/auth/passkeys.ts")
        (target / source).parent.mkdir(parents=True)
        shutil.copy(Path("frontend") / source, target / source)
        (target / "node_modules").symlink_to(Path("frontend/node_modules").resolve(strict=True))
        env.update(RUN_PASSKEY_BROWSER="1", PASSKEY_TEST_ORIGIN=os.environ["PASSKEY_TEST_ORIGIN"],
                   PLAYWRIGHT_BROWSERS_PATH=os.environ["PASSKEY_TEST_CACHE"])
    if os.getenv("PASSKEY_RESTORE_CID"):
        env.update(PASSKEY_SOURCE_CID=os.environ["CAPACITY_CID"], DOCKER_HOME=os.environ["HOME"])
        for key in ("PASSKEY_RESTORE_CID", "PASSKEY_RESTORE_PORT", "PASSKEY_RESTORE_MARKER", "DOCKER_HOST"):
            if key in os.environ:
                env[key] = os.environ[key]
    env["MIXED_CAPACITY_DRILL"] = os.environ["MIXED_CAPACITY_DRILL"]
    if os.environ["CAPACITY_HTTP"] == "2":
        env.update(API_WORKERS="2", DB_POOL_SIZE="8", DB_MAX_OVERFLOW="0",
                   DB_POOL_TIMEOUT_SECONDS="30", DB_RECEIPT_POOL_SIZE="2")
    if os.environ["CAPACITY_HTTP"] in ("1","2"):
        env["CAPACITY_CID"] = os.environ["CAPACITY_CID"]
    if os.getenv("CAPACITY_TIERS"):
        env["CAPACITY_TIERS"] = os.environ["CAPACITY_TIERS"]
        env["DB_POOL_PING_IDLE_MS"] = "500" if env["CAPACITY_TIERS"] == "idle" else "0"
    if os.getenv("OUTAGE_REDIS_PORT"):
        env["REDIS_URL"] = f"redis://127.0.0.1:{os.environ['OUTAGE_REDIS_PORT']}/0"
        if env.get("CAPACITY_TIERS") in ("redis", "compact", "tuned", "wide", "lb", "lb6", "lb8", "native", "native6"):
            env["DASHBOARD_CACHE_TTL_SECONDS"] = "2"
            if env["CAPACITY_TIERS"].startswith("native"):
                workers = "2" if env["CAPACITY_TIERS"] == "native" else "3"
                env.update(API_WORKERS=workers, DB_POOL_SIZE="4", DB_POOL_PING_IDLE_MS="500")
            elif env["CAPACITY_TIERS"].startswith("lb"):
                workers = {"lb": "2", "lb6": "3", "lb8": "4"}[env["CAPACITY_TIERS"]]
                env.update(API_WORKERS=workers, DB_POOL_SIZE="4", DB_POOL_PING_IDLE_MS="500")
            elif env["CAPACITY_TIERS"] == "compact":
                env.update(DB_POOL_SIZE="4", DB_POOL_PING_IDLE_MS="500")
            elif env["CAPACITY_TIERS"] == "wide":
                env.update(API_WORKERS="4", DB_POOL_SIZE="6", DB_POOL_PING_IDLE_MS="500")
            elif env["CAPACITY_TIERS"] == "tuned":
                env.update(API_WORKERS="3", DB_POOL_PING_IDLE_MS="500")
        else:
            env["OUTAGE_DRILL"] = "1"
    if os.getenv("MOBILE_SYNC_HTTP"):
        assert os.environ["OUTAGE_REDIS_PORT"]
        env.pop("OUTAGE_DRILL", None)
        env.update(MOBILE_SYNC_HTTP="1", FIRST_PASS=os.getenv("MOBILE_HTTP_FIRST", "0"), SCALE_ACCOUNTS=os.environ["MOBILE_SYNC_HTTP"],
                   DB_POOL_SIZE="8", DB_MAX_OVERFLOW="0", DB_POOL_TIMEOUT_SECONDS="30",
                   BIOMETRIC_ISOLATED_THREADS="true", ACCESS_TOKEN_EXPIRE_MINUTES="1440")
    if sys.argv[1:] == ["--rollback-drill"]:
        import tarfile
        baseline = "0bab090eacd40dbc9cbf2b33e1fbea9500cbf09c"
        old = Path(work, "previous")
        old.mkdir()
        archive = Path(work, "baseline.tar")
        subprocess.run(["git", "archive", "-o", archive, baseline, "app"], check=True)
        with tarfile.open(archive) as source:
            source.extractall(old, filter="data")
        for directory in (old, Path(work)):
            shutil.copy("scripts/rollback_drill.py", directory)
        sys.exit(subprocess.run([sys.executable, "rollback_drill.py"], cwd=work, env=env).returncode)
    if os.environ.get('PILOT_CAPACITY') == '1':
        env['PILOT_CAPACITY'] = '1'
        if os.getenv("CAPACITY_POOL") == "1":
            # Match the default bounded cluster API without importing host .env.
            env.update(DB_POOL_SIZE="8", DB_MAX_OVERFLOW="0", DB_POOL_TIMEOUT_SECONDS="30")
        if os.environ.get("SCALE_ACCOUNTS"):
            # Like the attendance fixture TTL, exclude sequential setup time from
            # the burst. This environment is local to this disposable subprocess.
            env.update(CAPACITY_POOL=os.getenv("CAPACITY_POOL", "0"), SCALE_ACCOUNTS=os.environ["SCALE_ACCOUNTS"], FIRST_PASS=os.getenv("FIRST_PASS", "0"),
                       BIOMETRIC_ISOLATED_THREADS="true", ACCESS_TOKEN_EXPIRE_MINUTES="1440")
    result = subprocess.run([sys.executable, "-m", "pytest", "-q", "--tb=short", *sys.argv[1:]],
                            cwd=work, env=env)
    if result.returncode == 0 and os.environ.get("DRILL_CONTAINER"):
        script = "recovery_drill.py" if os.environ.get("RECOVERY_DRILL") else "receipt_drill.py"
        shutil.copy(Path("scripts", script), work)
        if os.getenv("RECOVERY_COPY"):
            env["RECOVERY_COPY"] = "1"
        env["DRILL_CONTAINER"] = os.environ["DRILL_CONTAINER"]
        env["RECEIPT_STANDBY"] = "receipt_drill"
        env["RECEIPT_STANDBY_DSN"] = (
            f"postgresql://postgres:{password}@127.0.0.1:{os.environ['DRILL_PORT']}/attendance_test"
        )
        env["HOME"] = os.environ["HOME"]
        if "DOCKER_HOST" in os.environ:
            env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
        result = subprocess.run([sys.executable, script], cwd=work, env=env)
    sys.exit(result.returncode)
PYTHON

if [[ "${1:-}" == "--rollback-drill" ]]; then
  # Only the just-created disposable PostGIS receives these clone operations.
  docker exec -i -u postgres "$cid" sh -es -- "$marker" <<'RESTORE_DRILL'
set -eu
source_db=attendance_test
attestation=$(psql -XAt -v ON_ERROR_STOP=1 -d "$source_db" -c "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = current_database()")
test "$attestation" = "disposable:$1"
snapshot() {
  psql -XAt -v ON_ERROR_STOP=1 -d "$1" <<'SQL'
SELECT version_num FROM alembic_version ORDER BY version_num;
SELECT to_jsonb(t) FROM employees t ORDER BY id;
SELECT to_jsonb(t) FROM attendance_sessions t ORDER BY id;
SELECT to_jsonb(t) FROM sos_events t ORDER BY id;
SQL
}
expected=$(snapshot "$source_db")
test "$(psql -XAt -d "$source_db" -c 'SELECT count(*) FROM sos_events')" = 6
test "$(psql -XAt -d "$source_db" -c 'SELECT count(*) FROM attendance_sessions')" = 3
# An incompatible migration affects only a copy. Never downgrade the source.
pg_dump -Fc -d "$source_db" -f /tmp/synthetic.dump
createdb incompatible_copy
pg_restore --exit-on-error --single-transaction -d incompatible_copy /tmp/synthetic.dump
psql -Xq -v ON_ERROR_STOP=1 -d incompatible_copy -c 'ALTER TABLE sos_events RENAME TO incompatible_events'
test "$(psql -XAt -d incompatible_copy -c "SELECT to_regclass('sos_events') IS NULL")" = t
createdb restored_copy
pg_restore --exit-on-error --single-transaction -d restored_copy /tmp/synthetic.dump
actual=$(snapshot restored_copy)
source_after=$(snapshot "$source_db")
test "$expected" = "$actual"
test "$source_after" = "$actual"
echo "Isolated restore OK: revision, personnel, 3 attendance sessions, 6 SOS events; source unchanged"
RESTORE_DRILL
fi
