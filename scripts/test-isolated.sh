#!/usr/bin/env bash
# Only provision a new, local, tmpfs-backed PostGIS. Never accept an existing target.
set -euo pipefail
cd "$(dirname "$0")/.."
py="${PYTHON:-$PWD/.venv/bin/python}"
test -x "$py"
mixed=0
if [[ "${1:-}" == "--mixed-capacity" ]]; then
  mixed=1
  set -- tests/test_mixed_capacity.py -s
fi
export MIXED_CAPACITY_DRILL=$mixed
drill=0
ports=()
unset RECOVERY_COPY RECOVERY_DRILL PILOT_CAPACITY SCALE_ACCOUNTS FIRST_PASS
if [[ "${1:-}" == "--scale-capacity" ]]; then
  case "${2:-}" in
    1000|5000|10000) export SCALE_ACCOUNTS="$2" ;;
    *) echo "Expected 1000, 5000 or 10000 registered users" >&2; exit 2 ;;
  esac
  case "${3:-}" in
    --first-pass) export FIRST_PASS=1 ;;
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
export POSTGRES_PASSWORD="$(openssl rand -hex 24)"
marker="$(openssl rand -hex 16)"
cid=$(docker run --rm -d --pull=never --tmpfs /var/lib/postgresql/data:rw \
  ${ports[@]+"${ports[@]}"} -p 127.0.0.1::5432 -e POSTGRES_PASSWORD -e POSTGRES_DB=attendance_test postgis/postgis:16-3.5)
unset OUTAGE_REDIS_PORT
redis_cid=""
cleanup_disposable_dependencies() {
  if [[ -n "$redis_cid" ]]; then docker stop "$redis_cid" >/dev/null || true; fi
  docker stop "$cid" >/dev/null
}
trap cleanup_disposable_dependencies EXIT
if [[ "${1:-}" == "--outage-drill" ]]; then
  redis_cid=$(docker run --rm -d --pull=never --tmpfs /data:rw -p 127.0.0.1::6379 redis:7.4-alpine)
  OUTAGE_REDIS_PORT=$(docker port "$redis_cid" 6379/tcp | sed -n 's/^127.0.0.1://p')
  [[ "$OUTAGE_REDIS_PORT" =~ ^[0-9]+$ && "$OUTAGE_REDIS_PORT" != 6379 ]]
  export OUTAGE_REDIS_PORT
  set -- tests/test_priority_queues.py tests/test_health.py tests/test_guard_routes.py::test_sos_receipt_after_standby_timeout tests/test_mobile_push.py tests/test_driver_offline.py::test_mock_push_delivery tests/test_policy_workflow.py::test_archive_and_expiry_reminder_once --show-capture=no
fi
port=$(docker port "$cid" 5432/tcp | sed -n 's/^127.0.0.1://p')
[[ "$port" =~ ^[0-9]+$ && "$port" != 5432 ]]
for i in {1..60}; do
  if docker exec "$cid" pg_isready -h 127.0.0.1 -U postgres -d attendance_test >/dev/null; then break; fi
  sleep 1
done
docker exec "$cid" psql -v ON_ERROR_STOP=1 -U postgres -d attendance_test \
  -c "COMMENT ON DATABASE attendance_test IS 'disposable:$marker'" >/dev/null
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
    for helper in ("provision_security.py", "pilot_metrics.py", "mobile_uat.py", "release_review.py", "scale_mobile.py",
                   "pilot_readiness.py", "pilot_rollout.py", "check_receipt_stack.py",
                   "drill_receipt_tls.py", "production_compose.py", "check_cluster_promotion.py"):
        shutil.copy(Path("scripts", helper), Path(work, "scripts"))
    shutil.copy("alembic.ini", work)
    renderer = Path("docker/seaweedfs/render_s3_config.py")
    Path(work, renderer.parent).mkdir(parents=True)
    shutil.copy(renderer, Path(work, renderer))
    for source in [*Path(".").glob("docker-compose.cluster*.yml"), Path("docker/cluster-check.py"),
                   *Path("docker").glob("cluster-*.env.example")]:
        shutil.copy(source, Path(work, source))
    port, password = os.environ["FIXTURE_PORT"], os.environ["POSTGRES_PASSWORD"]
    env = dict(
        HOME=work, PATH=os.environ["PATH"], APP_ENV="test", FIXTURE_DB_MARKER=os.environ["FIXTURE_DB_MARKER"],
        DATABASE_URL=f"postgresql+asyncpg://postgres:{password}@127.0.0.1:{port}/attendance_test",
        REDIS_URL="redis://127.0.0.1:1/0",
    )
    env["MIXED_CAPACITY_DRILL"] = os.environ["MIXED_CAPACITY_DRILL"]
    if os.getenv("OUTAGE_REDIS_PORT"):
        env.update(OUTAGE_DRILL="1", REDIS_URL=f"redis://127.0.0.1:{os.environ['OUTAGE_REDIS_PORT']}/0")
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
        if os.environ.get("SCALE_ACCOUNTS"):
            # Like the attendance fixture TTL, exclude sequential setup time from
            # the burst. This environment is local to this disposable subprocess.
            env.update(SCALE_ACCOUNTS=os.environ["SCALE_ACCOUNTS"], FIRST_PASS=os.getenv("FIRST_PASS", "0"),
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
