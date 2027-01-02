"""Synthetic T20 exercise. Run only via scripts/test-isolated.sh --recovery-drill."""

import asyncio
import base64
import hashlib
import io
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import asyncpg
from cryptography.exceptions import InvalidTag
from PIL import Image
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.backups import vault
from app.backups.receipts import wait_replay
from app.backups.reconcile import CRITICAL, reconcile
from tests.disposable import attest, check_target

DB = "attendance_test"
POSTGRES = "postgis/postgis:16-3.5"
BATCH = "synthetic-batch-26"
POINT = "ticket26_confirmed"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def docker(*args, data=None):
    return subprocess.run(
        ["docker", *args], input=data, check=True, stdout=subprocess.PIPE, timeout=180
    ).stdout


@contextmanager
def temporary(*args):
    cid = docker("run", "--rm", "-d", "--pull=never", *args).decode().strip()
    try:
        yield cid
    finally:
        docker("stop", "-t", "2", cid)


def port(cid, internal):
    value = docker("port", cid, f"{internal}/tcp").decode().strip()
    require(re.fullmatch(r"127\.0\.0\.1:\d+", value), "Non-loopback publication")
    return int(value.split(":")[1])


def pg(cid, *args, data=None):
    return docker("exec", "-i", "-u", "postgres", cid, *args, data=data)


class Archive:
    """Only ciphertext leaves the fixture workspace for the isolated archive store."""

    def __init__(self, cid):
        self.cid = cid
        self.digests = {}

    def put(self, name, raw):
        require(name not in self.digests and raw, "Missing or duplicate backup")
        with tempfile.TemporaryFile() as out:
            vault.encrypt(io.BytesIO(raw), out, int(time.time()), len(raw))
            out.seek(0)
            sealed = out.read()
        docker(
            "exec",
            "-i",
            self.cid,
            "sh",
            "-ec",
            'umask 077; cat > "/vault/$1"',
            "store",
            name,
            data=sealed,
        )
        self.digests[name] = hashlib.sha256(raw).digest()
        require(self.read(name) == raw, "Backup readback mismatch")

    def read(self, name, *, damaged=False):
        sealed = docker("exec", self.cid, "cat", "/vault/" + name)
        if damaged:
            sealed = sealed[:-1] + bytes([sealed[-1] ^ 1])
        out = io.BytesIO()
        _, size = vault.decrypt(io.BytesIO(sealed), out)
        raw = out.getvalue()
        require(
            size == len(raw) and hashlib.sha256(raw).digest() == self.digests[name],
            "Archive identity mismatch",
        )
        return raw


class Secondary:
    """Round trip the five synthetic inputs across independent tmpfs mounts."""

    def __init__(self, stack, store):
        self.cid = stack.enter_context(temporary(
            "--network=none", "--read-only", "--tmpfs", "/work:rw,mode=1777",
            "--tmpfs", "/second:rw,mode=1777", "-w", "/work",
            "--entrypoint", "sleep", "smart-attendance-api:latest", "infinity",
        ))
        self.execute("mkdir", "-p", "app/backups", "export", "local", "/second/private")
        self.execute("chmod", "700", "export", "local", "/second/private")
        self.execute("touch", "app/__init__.py", "app/backups/__init__.py")
        for module in ("vault", "verified_cycle", "recover_cycle"):
            path = f"app/backups/{module}.py"
            self.write(path, Path(path).read_bytes())
        for part in ("base", "wal", "database", "config", "objects"):
            self.write("export/" + part, store.read("photo" if part == "objects" else part))
        self.execute("python", "-B", "-c", """
import os, base64, json
from pathlib import Path
from app.backups.verified_cycle import run
from app.backups.recover_cycle import recover
from app.backups import vault
os.environ['DATABASE_BACKUP_KEY'] = base64.b64encode(os.urandom(32)).decode()
vault.ROOT = Path.cwd()
state = Path('state')
remote = Path('/second/private')
run(Path('export'), Path('local'), remote, state)
cycle = json.loads(state.read_text())['cycle']
Path('export').rename('offline_input')
Path('local').rename('offline_primary')
Path('private').mkdir(mode=0o700)
recover(remote / cycle, Path('private/recovered'))
""")

    def execute(self, *args, data=None):
        return docker("exec", "-i", self.cid, *args, data=data)

    def write(self, path, data):
        self.execute("sh", "-ec", 'umask 077; cat > "$1"', "write", path, data=data)

    def read(self, name):
        return self.execute("cat", "private/recovered/" + ("objects" if name == "photo" else name))


async def seed_receipt(conn, store):
    org, employee = await conn.fetchrow("SELECT organization_id,employee_id FROM sos_events")
    proof, event = uuid4(), uuid4()
    photo = io.BytesIO()
    Image.new("RGB", (128, 128), (33, 85, 164)).save(photo, "JPEG")
    raw = photo.getvalue()
    digest = hashlib.sha256(raw).hexdigest()
    key = f"{org}/{proof}.jpg"
    store.put("photo", raw)
    async with conn.transaction():
        await conn.execute(
            """INSERT INTO attendance_events
            (id,organization_id,employee_id,event_type,event_timestamp,server_received_at,
             geofence_status,geofence_result,biometric_status,idempotency_key,client_event_id,
             source,sync_batch_id,sync_status,metadata)
            VALUES ($1,$2,$3,'check_in',now(),now(),'inside','{}','not_required',
                    'proof-26','event-26','offline',$4,'pending_review','{}')""",
            event,
            org,
            employee,
            BATCH,
        )
        await conn.execute(
            """INSERT INTO attendance_sync_batches
            (id,organization_id,employee_id,batch_id,received_at,processing_status,item_count,item_results)
            VALUES (gen_random_uuid(),$1,$2,$3,now(),'completed',1,$4::json)""",
            org,
            employee,
            BATCH,
            json.dumps(
                [
                    {
                        "client_event_id": "event-26",
                        "status": "pending_review",
                        "event_id": str(event),
                    }
                ]
            ),
        )
        await conn.execute(
            """INSERT INTO attendance_evidence_artifacts
            (id,organization_id,employee_id,attendance_event_id,artifact_type,storage_backend,storage_key,
             content_type,byte_size,sha256,captured_at,server_received_at,retention_expires_at,watermark)
            VALUES ($1,$2,$3,$4,'clock_in_selfie','local',$5,'image/jpeg',$6,$7,now(),now(),now()+interval '1 day',json_build_object('proof_id',$1::uuid))""",
            proof,
            org,
            employee,
            event,
            key,
            len(raw),
            digest,
        )
        await conn.execute(
            """INSERT INTO attendance_audit_logs
            (id,organization_id,employee_id,action,decision,metadata)
            VALUES (gen_random_uuid(),$1,$2,'drill.received','review',$3::json)""",
            org,
            employee,
            json.dumps({"proof": str(proof), "event": str(event)}),
        )
    return time.monotonic()


async def verify_objects(conn, store):
    rows = await conn.fetch(
        """SELECT a.id,a.storage_key,a.sha256,a.byte_size
        FROM attendance_evidence_artifacts a
        JOIN attendance_events e ON (e.id,e.organization_id,e.employee_id) =
           (a.attendance_event_id,a.organization_id,a.employee_id)
        JOIN attendance_sync_batches b ON (b.batch_id,b.organization_id,b.employee_id) =
           (e.sync_batch_id,e.organization_id,e.employee_id)
        JOIN attendance_audit_logs l ON l.organization_id=a.organization_id AND l.employee_id=a.employee_id
          AND l.metadata->>'proof'=a.id::text AND l.metadata->>'event'=e.id::text
        WHERE l.action='drill.received' AND b.batch_id=$1 AND e.sync_status='pending_review'
        AND a.retention_expires_at>now() AND b.item_results->0->>'event_id'=e.id::text""",
        BATCH,
    )
    require(len(rows) == 1, "Receipt/evidence/audit mismatch")
    row = rows[0]
    path = Path("storage/attendance-evidence", row["storage_key"])
    require(
        path.resolve().is_relative_to(Path("storage/attendance-evidence").resolve()), "Invalid key"
    )
    path.parent.mkdir(parents=True, exist_ok=True)

    def valid():
        return (
            path.is_file()
            and path.stat().st_size == row["byte_size"]
            and hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]
        )

    require(not valid(), "Missing photo accepted")
    raw = store.read("photo")
    path.write_bytes(bytes(len(raw)))
    require(not valid(), "Corrupt photo accepted")
    path.write_bytes(raw)
    require(valid(), "Photo restore failed")
    with Image.open(path) as restored:
        restored.verify()
    for table in (
        "attendance_sync_batches",
        "attendance_events",
        "attendance_evidence_artifacts",
        "sos_events",
    ):
        require(await conn.fetchval(f"SELECT count(*) FROM {table}") == 1, "Cardinality mismatch")


async def reject_divergence(live, candidate):
    """Mutate only the isolated recovery candidate inside disposable savepoints."""
    probes = {
        "identity": ("UPDATE users SET is_active = NOT is_active", "identitas"),
        "receipt": ("UPDATE attendance_sync_batches SET item_results = '[]'", "attendance_sync_batches"),
        "evidence": ("UPDATE attendance_evidence_artifacts SET sha256 = repeat('0',64)",
                     "attendance_evidence_artifacts"),
    }
    for name, (statement, reason) in probes.items():
        savepoint = candidate.transaction()
        await savepoint.start()
        try:
            require(await candidate.execute(statement) != "UPDATE 0", "Empty probe " + name)
            await reconcile(live, candidate)
        except vault.Problem as exc:
            require(reason in str(exc), "Unexpected refusal for " + name)
        else:
            raise RuntimeError("Divergent recovery accepted for " + name)
        finally:
            await savepoint.rollback()
    return sorted(probes)


def check_replay_outage(dest, client, headers, path):
    """Hold WAL replay on the newly restored standby, never the source."""
    def sql(port_number, statement):
        return pg(dest, "psql", "-XAtq", "-v", "ON_ERROR_STOP=1",
                  "-p", port_number, "-d", DB, "-c", statement).strip()

    require(sql("5433", "SELECT pg_is_in_recovery()") == b"t", "Expected a replica")
    try:
        sql("5433", "SELECT pg_wal_replay_pause()")
        deadline = time.monotonic() + 20
        while sql("5433", "SELECT pg_get_wal_replay_pause_state()") != b"paused":
            require(time.monotonic() < deadline, "Could not pause recovery")
            time.sleep(0.1)
        # Advance the target even if the receipt read has no database side effect.
        sql("5432", "SELECT pg_create_restore_point('drill_replica_delay')")
        pending = client.get(path, headers=headers)
        require(pending.status_code == 503 and pending.json().get("code") == "receipt_pending",
                "Receipt released without replay")
    finally:
        sql("5433", "SELECT pg_wal_replay_resume()")


def smoke(url, redis_port, secret, sos, dest):
    os.environ["DATABASE_URL"] = url.render_as_string(hide_password=False)
    os.environ["REDIS_URL"] = f"redis://:{secret}@127.0.0.1:{redis_port}/0"
    from fastapi.testclient import TestClient

    from tests.conftest import EMPLOYEE_FIXTURE_EMAIL, app, auth_headers

    with TestClient(app) as client:
        # A newly started standby can still be catching up. Include this wait in RTO.
        deadline = time.monotonic() + 45
        consecutive = misses = 0
        while consecutive < 2:
            require(time.monotonic() < deadline, "API unavailable")
            status = client.get("/health/ready").status_code
            require(status in (200, 503), "Unexpected readiness response")
            if status == 503:
                consecutive = 0
                misses += 1
                time.sleep(1)
            else:
                consecutive += 1
        headers = auth_headers(client, EMPLOYEE_FIXTURE_EMAIL)
        path = "/api/v1/attendance/sync/batches/" + BATCH
        check_replay_outage(dest, client, headers, path)
        result = client.get(path, headers=headers)
        require(
            result.status_code == 200 and result.json()["results"][0]["status"] == "pending_review",
            "Receipt not accessible",
        )
        original = sos.pop("id")
        retry = client.post("/api/v1/guard/sos", headers=headers, json=sos)
        require(
            retry.status_code == 201
            and retry.json()["duplicate"]
            and retry.json()["id"] == original,
            "SOS retry mismatch",
        )
        require(
            client.post(
                "/api/v1/guard/sos", headers=headers, json={**sos, "latitude": 0}
            ).status_code
            == 409,
            "Altered SOS accepted",
        )
        return misses


async def drill(stack):
    engine = create_async_engine(os.environ["DATABASE_URL"])
    marker = os.environ["FIXTURE_DB_MARKER"]
    check_target(os.environ["APP_ENV"], engine.url, marker)
    cid = os.environ["DRILL_CONTAINER"]
    require(re.fullmatch("[0-9a-f]{64}", cid), "Unknown fixture")
    async with engine.begin() as conn:
        await attest(conn, marker)
        await conn.execute(
            text("CREATE TABLE alembic_version(version_num varchar(32) PRIMARY KEY)")
        )
        await conn.execute(text("INSERT INTO alembic_version VALUES ('fixture')"))
        await conn.execute(text("CREATE TABLE drill_marker (irreversible_change boolean)"))
    vault.ROOT = Path.cwd()
    os.environ["DATABASE_BACKUP_KEY"] = base64.b64encode(os.urandom(32)).decode()
    store = Archive(
        stack.enter_context(
            temporary(
                "--network=none", "--tmpfs", "/vault:rw", "redis:7.4-alpine", "sleep", "infinity"
            )
        )
    )
    release_config = b'{"environment":"synthetic"}'
    store.put("config", release_config)
    store.put("older", pg(cid, "pg_dump", "-Fc", DB))
    pg(cid, "pg_basebackup", "-D", "/tmp/base26", "-c", "fast", "-X", "stream")
    store.put("base", pg(cid, "tar", "czf", "-", "-C", "/tmp/base26", "."))
    opts = {"host": engine.url.host, "user": engine.url.username, "password": engine.url.password}
    live = await asyncpg.connect(**opts, port=engine.url.port, database=DB)
    stack.push_async_callback(live.close)
    last = await seed_receipt(live, store)
    async with engine.connect() as conn:
        await asyncio.wait_for(wait_replay(conn, "receipt_drill"), timeout=20)
    await engine.dispose()
    budgets = {"transactions": (300,3600), "evidence": (900,7200), "dashboard": (300,3600),
               "history": (86400,14400), "payroll_billing": (300,7200)}
    checkpoints = dict.fromkeys(("transactions", "evidence", "dashboard"), last)
    await live.execute("""INSERT INTO report_editions
        (id, office_id, start, "end", payroll, revision, state, history, snapshot)
        SELECT gen_random_uuid(),office_id,current_date-2,current_date-1,flag,1,'draft','[]',
               '{"fixture":"history"}' FROM sos_events CROSS JOIN (VALUES (true),(false)) f(flag)""")
    checkpoints["history"] = time.monotonic()
    await live.execute("""INSERT INTO billing_runs
        (id, organization_id, office_id, period_start, period_end, status, idempotency_key,
         generated_by, summary, rows, filters)
        SELECT gen_random_uuid(),s.organization_id,s.office_id,current_date-2,current_date-1,
               'draft','drill-billing',e.user_id,'{"fixture":"billing"}','[]','{}'
        FROM sos_events s JOIN employees e ON e.id=s.employee_id""")
    checkpoints["payroll_billing"] = time.monotonic()
    if os.getenv("RECOVERY_COPY"):
        store.put("database", pg(cid, "pg_dump", "-Fc", DB))
    target = await live.fetchval("SELECT pg_walfile_name(pg_create_restore_point($1))", POINT)
    await live.execute("INSERT INTO drill_marker VALUES (true)")
    await live.execute("SELECT pg_switch_wal()")
    require(re.fullmatch("[A-F0-9]{24}", target), "Invalid WAL file")
    store.put("wal", pg(cid, "cat", "/var/lib/postgresql/data/pg_wal/" + target))
    backup = Secondary(stack, store) if os.getenv("RECOVERY_COPY") else store
    incident = time.monotonic()
    started = datetime.now(UTC).isoformat()
    async with live.transaction():
        await live.execute("""DO $$ DECLARE r record; BEGIN
           FOR r IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename
           LOOP EXECUTE format('LOCK TABLE public.%I IN SHARE MODE', r.tablename); END LOOP;
           END $$""")
        store.put("pre", pg(cid, "pg_dump", "-Fc", DB))
        vault.audit(vault.SYSTEM, "Synthetic T20", "Pre-Restore")
        pg(cid, "createdb", "-T", "template0", "older")
        pg(cid, "pg_restore", "--exit-on-error", "-d", "older", data=store.read("older"))
        old = await asyncpg.connect(**opts, port=engine.url.port, database="older")
        try:
            async with old.transaction():
                await reconcile(live, old)
        except vault.Problem as exc:
            if "attendance_sync_batches" not in str(exc):
                raise
        else:
            raise RuntimeError("Stale backup accepted")
        finally:
            await old.close()
        try:
            store.read("photo", damaged=True)
        except InvalidTag:
            pass
        else:
            raise RuntimeError("Unauthenticated archive accepted")
        if backup is not store:
            pg(cid, "createdb", "-T", "template0", "logical")
            pg(cid, "pg_restore", "--exit-on-error", "-d", "logical", data=backup.read("database"))
            logical = await asyncpg.connect(**opts, port=engine.url.port, database="logical")
            try:
                async with logical.transaction():
                    await reconcile(live, logical)
            finally:
                await logical.close()
        dest = stack.enter_context(
            temporary(
                "-p",
                "127.0.0.1::5432",
                "--tmpfs",
                "/var/lib/postgresql/data:rw",
                "--entrypoint",
                "sleep",
                POSTGRES,
                "infinity",
            )
        )
        docker("exec", dest, "install", "-d", "-m", "0700", "-o", "postgres", "/tmp/recovery26")
        pg(dest, "tar", "xzf", "-", "-C", "/tmp/recovery26", data=backup.read("base"))
        pg(dest, "sh", "-ec", 'cat > "/tmp/$1"', "wal", target, data=backup.read("wal"))
        config = f"""
restore_command = 'cp /tmp/%f %p'
recovery_target_name = '{POINT}'
recovery_target_action = 'promote'
listen_addresses = '*'
"""
        pg(
            dest,
            "sh",
            "-ec",
            "cd /tmp/recovery26 && cat >> postgresql.auto.conf && touch recovery.signal",
            data=config.encode(),
        )
        pg(dest, "pg_ctl", "-D", "/tmp/recovery26", "-l", "/tmp/restore.log", "-w", "start")
        recovered_port = port(dest, 5432)
        candidate = await asyncpg.connect(**opts, port=recovered_port, database=DB)
        stack.push_async_callback(candidate.close)
        async with asyncio.timeout(40):
            while await candidate.fetchval("SELECT pg_is_in_recovery()"):
                await asyncio.sleep(0.1)
        require(await candidate.fetchval("SELECT count(*) FROM drill_marker") == 0, "Passed target")
        async with candidate.transaction():
            rejected = await reject_divergence(live, candidate)
            await reconcile(live, candidate)
            require(not await candidate.fetchval(
                "SELECT EXISTS(SELECT FROM refresh_tokens WHERE revoked_at IS NULL)"
            ), "Unrevoked sessions on recovery candidate")
            previous_versions = dict(await live.fetch("SELECT id,token_version FROM users"))
            restored_versions = dict(await candidate.fetch("SELECT id,token_version FROM users"))
            require(previous_versions and previous_versions.keys() == restored_versions.keys()
                    and all(restored_versions[k] > v for k, v in previous_versions.items()),
                    "Previous access tokens might remain valid")
            measured = {"transactions": time.monotonic() - incident}
            await verify_objects(candidate, backup)
            measured["evidence"] = time.monotonic() - incident
            require(await candidate.fetchval(
                "SELECT count(*) FROM report_editions WHERE snapshot->>'fixture'='history'"
            ) == 2, "Missing report editions")
            measured["history"] = time.monotonic() - incident
            require(await candidate.fetchval(
                "SELECT count(*) FROM billing_runs WHERE summary->>'fixture'='billing'"
            ) == 1, "Missing billing run")
            measured["payroll_billing"] = time.monotonic() - incident
        sos = await candidate.fetchval("""SELECT json_build_object('id',id,'office_id',office_id,
            'latitude',latitude,'longitude',longitude,'gps_accuracy_meters',gps_accuracy_meters,
            'idempotency_key',idempotency_key,'triggered_at',triggered_at)::text FROM sos_events""")
        pg(
            dest,
            "pg_basebackup",
            "-D",
            "/tmp/drillstandby",
            "-c",
            "fast",
            "-X",
            "stream",
            "-C",
            "-S",
            "receipt_drill",
            "-R",
        )
        pg(
            dest,
            "sh",
            "-ec",
            """echo "primary_conninfo = 'host=/var/run/postgresql application_name=receipt_drill user=postgres'" >> /tmp/drillstandby/postgresql.auto.conf
pg_ctl -D /tmp/drillstandby -o '-p 5433 -c listen_addresses=' -l /tmp/replay.log -w start""",
        )
        secret = os.urandom(24).hex()
        redis = stack.enter_context(
            temporary(
                "-p", "127.0.0.1::6379", "redis:7.4-alpine", "redis-server", "--requirepass", secret
            )
        )
        misses = smoke(engine.url.set(port=recovered_port), port(redis, 6379), secret, json.loads(sos), dest)
        require(await candidate.fetchval("SELECT count(*) FROM sos_events") == 1, "Duplicate SOS")
        vault.audit(vault.SYSTEM, "Synthetic T20", "PITR")
        require(vault.history()[0]["name"] == "PITR", "External audit missing")
        require(backup.read("config") == release_config, "Configuration mismatch")
        require(await candidate.fetchval(
            "SELECT count(DISTINCT employee_id) FROM attendance_events WHERE sync_batch_id=$1", BATCH
        ) == 1, "Dashboard source mismatch")
        measured["dashboard"] = time.monotonic() - incident
        elapsed = time.monotonic() - incident
        age = incident - last
        result = {
            "incident_utc": started,
            "environment": "local_synthetic",
            "tables": len(CRITICAL),
            "rpo_seconds": round(age, 3),
            "rto_seconds": round(elapsed, 3),
            "proofs": 1,
            "missing": 0,
            "duplicates": 0,
            "old_rejected": True,
            "tampered_rejected": True,
            "rejected_divergence": rejected,
            "standby_delay_withheld": True,
            "prior_sessions_revoked": True,
            "pitr": True,
            "ready": True,
            "initial_not_ready": misses,
            "budgets_seconds": budgets,
            "secondary_copy": backup is not store,
            "class_seconds": {k: [round(incident - checkpoints[k], 3), round(measured[k], 3)]
                              for k in budgets},
            "passed": all(0 <= age <= a and 0 <= elapsed <= b for a,b in budgets.values()),
        }
        print("T20_RESULT", json.dumps(result))
        require(result["passed"], "Recovery time budget exceeded")


async def main():
    from contextlib import AsyncExitStack

    async with AsyncExitStack() as stack:
        await drill(stack)


if __name__ == "__main__":
    asyncio.run(main())
