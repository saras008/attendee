"""Single-host Postgres backup worker. No Docker socket or shell commands."""

import asyncio
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import asyncpg
from sqlalchemy.engine import make_url

from app.backups import cutover
from app.backups import vault as v
from app.backups.reconcile import reconcile

log = logging.getLogger(__name__)
LIVE = "attendance"


def credentials():
    url = make_url(os.environ["DATABASE_URL"])
    if url.database != LIVE:
        raise v.Problem("Database target tidak sesuai.")
    return {
        "host": url.host,
        "port": url.port or 5432,
        "user": url.username,
        "password": url.password,
    }


@asynccontextmanager
async def connect(name):
    conn = await asyncpg.connect(database=name, **credentials())
    try:
        yield conn
    finally:
        await conn.close()


def production():
    return os.getenv("APP_ENV", "").strip().lower() in {"prod", "production"}


def pg_env(*, backup=False):
    c = credentials()
    if production() and backup and c["user"] != "attendance_backup":
        c.update(user="attendance_backup", password=os.environ["ATTENDANCE_BACKUP_PASSWORD"])
    return {
        "PATH": os.environ["PATH"],
        "PGHOST": c["host"],
        "PGPORT": str(c["port"]),
        "PGUSER": c["user"],
        "PGPASSWORD": c["password"] or "",
        "PGCONNECT_TIMEOUT": "10",
    }


def dump(kind, size, actor):
    stamp = int(time.time())
    name = f"{stamp}-{kind}-{uuid4().hex}.dump"
    temp = v.ROOT / ".creating"
    try:
        v.check_space(size)
        temp.unlink(missing_ok=True)
        with (
            temp.open("xb") as out,
            subprocess.Popen(
                ["pg_dump", "-Fc", "--no-owner", "--no-acl", "--lock-wait-timeout=30s",
                 *(["--enable-row-security"] if production() else []), LIVE],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=pg_env(backup=True),
            ) as proc,
        ):
            try:
                v.encrypt(proc.stdout, out, stamp, size)
                if proc.wait() or out.tell() < 56:
                    raise v.Problem("pg_dump gagal.")
            finally:
                if proc.poll() is None:
                    proc.kill()
        with temp.open("rb") as source:
            if v.decrypt(source) != (stamp, size):
                raise v.Problem("Verifikasi arsip gagal.")
        temp.rename(v.ROOT / name)
        v.audit(actor, kind, name)
        return name
    finally:
        temp.unlink(missing_ok=True)


def check_version(source, expected):
    stat = os.fstat(source.fileno())
    if expected != [stat.st_ino, stat.st_size, stat.st_mtime_ns]:
        raise v.Problem("Arsip berubah setelah konfirmasi.")


def load(name, target, version):
    path = v.archive(name)
    v.check_space(path.stat().st_size)
    with path.open("rb") as source, tempfile.TemporaryFile(dir=v.ROOT) as plain:
        check_version(source, version)
        stamp, _ = v.decrypt(source, plain)
        check_version(source, version)
        if stamp != int(name[:10]):
            raise v.Problem("Waktu cadangan tidak cocok.")
        plain.seek(0)
        subprocess.run(
            ["pg_restore", "--exit-on-error", "--no-owner", "--no-acl", "-d", target],
            env=pg_env(),
            stdin=plain,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=7200,
        )


def stage(message):
    v.write_state("progress", message)


def pg_space(size):
    probe = Path("/capacity/free")
    if (
        not probe.exists()
        or time.time() - probe.stat().st_mtime > 60
        or int(probe.read_text()) * 1024 < size * 2 + v.RESERVE
    ):
        raise v.Problem("Kapasitas PostgreSQL tidak cukup atau belum terukur.")


async def restore(admin, name, actor, size, *, authorization):
    if authorization["expires"] < time.time():
        raise v.Problem("Permintaan restore sudah kedaluwarsa.")
    key = cutover.authority()
    path = v.archive(name)
    stat = path.stat()
    version = [stat.st_ino, stat.st_size, stat.st_mtime_ns]
    if key is not None and authorization.get("archive_version") != version:
        raise v.Problem("Arsip berubah setelah konfirmasi.")
    v.check_space(size + path.stat().st_size)
    with path.open("rb") as source:
        stamp, original_size = await asyncio.to_thread(v.decrypt, source)
    if stamp != int(name[:10]):
        raise v.Problem("Waktu cadangan tidak cocok.")
    pg_space(max(size, original_size))
    target = "candidate_" + uuid4().hex
    old = "previous_" + uuid4().hex
    v.write_state("maintenance", {"target": target, "old": old})
    await admin.execute(f"CREATE DATABASE {target} TEMPLATE template0")
    async with connect(LIVE) as live, live.transaction():
        stage("Menghentikan penulisan")
        await live.execute("SET LOCAL lock_timeout='30s'")
        # Hold SHARE through dump and validation. Other workers can read but cannot mutate.
        await live.execute("""DO $$ DECLARE t record; BEGIN
            FOR t IN SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename
            LOOP EXECUTE format('LOCK TABLE public.%I IN SHARE MODE',t.tablename); END LOOP;
            END $$""")
        authorized = await live.fetchval(
            """
            SELECT EXISTS(SELECT 1 FROM users u JOIN user_roles ur ON ur.user_id=u.id
            JOIN roles r ON r.id=ur.role_id JOIN refresh_tokens rt ON rt.user_id=u.id
            WHERE u.id=$1 AND u.is_active AND u.deleted_at IS NULL AND u.token_version=$2
            AND r.name='super_admin' AND rt.family_id=$3 AND rt.revoked_at IS NULL
            AND rt.expires_at>now() AND rt.audience='web' AND rt.mfa_method='webauthn')
        """,
            actor["actor"],
            authorization["version"],
            authorization["family"],
        )
        if not authorized:
            raise v.Problem("Sesi atau hak akses Super Admin berubah.")
        stage("Membuat Pre-Restore")
        try:
            pre_restore = await asyncio.to_thread(dump, "Pre-Restore", size, actor)
        except Exception:
            v.audit(actor, "Pre-Restore", result="Gagal")
            raise
        stage("Memulihkan ke database sementara")
        await asyncio.to_thread(load, name, target, version)
        stage("Memeriksa skema, akses dan absensi")
        async with connect(target) as candidate, candidate.transaction():
            # Do not allow another connection to mutate the validated candidate.
            await admin.execute(f"ALTER DATABASE {target} ALLOW_CONNECTIONS false")
            count = await reconcile(live, candidate)
            if key is not None:
                # --no-owner --no-acl deliberately omits service grants and ownership.
                from app.security.database_roles import grant

                await grant(candidate)
            v.audit(actor, "Tinjauan absensi luring", result=f"{count} kasus")
        if key is not None:
            stage("Menunggu persetujuan peralihan")
            await cutover.approve(
                key, actor=actor, archive=name, pre_restore=pre_restore,
                candidate=target, reviews=count,
            )
            if not await live.fetchval(
                """SELECT EXISTS (SELECT 1 FROM refresh_tokens
                WHERE user_id=$1 AND family_id=$2 AND revoked_at IS NULL
                AND expires_at>clock_timestamp() AND audience='web' AND mfa_method='webauthn')""",
                actor["actor"], authorization["family"],
            ):
                raise v.Problem("Sesi pemohon kedaluwarsa sebelum peralihan.")
        stage("Mengalihkan database")
        await admin.execute("ALTER DATABASE attendance ALLOW_CONNECTIONS false")
        await admin.execute(
            """SELECT pg_terminate_backend(pid,10000) FROM pg_stat_activity
                            WHERE datname='attendance' AND pid<>$1""",
            live.get_server_pid(),
        )
    async with admin.transaction():
        await admin.execute(f"ALTER DATABASE attendance RENAME TO {old}")
        await admin.execute(f"ALTER DATABASE {target} RENAME TO attendance")
        await admin.execute("ALTER DATABASE attendance ALLOW_CONNECTIONS true")


async def recover(admin):
    # A worker interruption must never replay a restore request.
    state = v.read_state("maintenance")
    if not state:
        return
    await admin.execute("ALTER DATABASE attendance ALLOW_CONNECTIONS true")
    for prefix in ("target", "old"):
        db = state[prefix]
        if not re.fullmatch("(previous|candidate)_[a-f0-9]{32}", db):
            raise v.Problem("Nama database sementara tidak valid.")
        await admin.execute(f"DROP DATABASE IF EXISTS {db}")
    (v.ROOT / "maintenance").unlink()


async def execute(job):
    actor, kind, name = job["actor"], job["kind"], job["name"]
    try:
        async with connect("postgres" if kind == "Restore" else LIVE) as admin:
            size = await admin.fetchval("SELECT pg_database_size('attendance')")
            if kind == "Restore":
                try:
                    await restore(admin, name, actor, size, authorization=job["authorization"])
                finally:
                    await recover(admin)
                v.audit(actor, kind, name)
            else:
                stage("Membuat cadangan")
                await asyncio.to_thread(dump, kind, size, actor)
        v.write_state("result", "Berhasil · " + kind)
    except Exception as exc:  # noqa: BLE001 - isolate each job without exposing credentials
        msg = (
            str(exc)
            if isinstance(exc, v.Problem)
            else "Proses gagal. Periksa konfigurasi dan arsip."
        )
        log.warning("Database job failed: %s", type(exc).__name__)
        v.audit(actor, kind, name, "Gagal · " + msg)
        v.write_state("result", msg)


async def restore_once():
    # Elevated credentials are only available to an operator-launched container.
    if not production() or credentials()["user"] != "attendance" or not v.configured():
        raise v.Problem("Konfigurasi pemulihan tidak sesuai.")
    with v.exclusive():
        if (v.ROOT / "maintenance").exists():
            async with connect("postgres") as admin:
                await recover(admin)
            v.audit(v.SYSTEM, "Pembersihan pemulihan terputus")
            return
        job = v.read_state("job") or {}
        if job.get("kind") != "Restore" or (v.ROOT / "running").exists():
            raise v.Problem("Tidak ada permintaan pemulihan yang tersedia.")
        (v.ROOT / "job").rename(v.ROOT / "running")
        await execute(job)
        (v.ROOT / "running").unlink()
        (v.ROOT / "progress").unlink(missing_ok=True)
        if v.read_state("result") != "Berhasil · Restore":
            raise v.Problem("Pemulihan gagal. Periksa audit.")


async def tick():
    now = datetime.now(v.WIB)
    if production() and credentials()["user"] != "attendance_backup":
        raise v.Problem("Worker rutin memerlukan akun backup.")
    v.write_state("heartbeat", int(time.time()))
    if production():
        if (v.ROOT / "maintenance").exists():
            stage("Perlu pemulihan oleh operator")
            return
        job = v.read_state("job") or {}
        if job.get("kind") == "Restore":
            if job.get("authorization", {}).get("expires", 0) >= time.time():
                stage("Menunggu operator pemulihan")
                return
            v.audit(job["actor"], "Restore", job["name"], "Kedaluwarsa")
            v.write_state("result", "Permintaan pemulihan kedaluwarsa.")
            (v.ROOT / "job").unlink()
            (v.ROOT / "progress").unlink(missing_ok=True)
            return
    if (v.ROOT / "maintenance").exists():
        async with connect("postgres") as admin:
            await recover(admin)
    if (v.ROOT / "running").exists():
        interrupted = v.read_state("running")
        v.audit(
            interrupted["actor"],
            interrupted["kind"],
            interrupted["name"],
            "Terputus · periksa database",
        )
        v.write_state("result", "Proses terputus. Periksa database.")
        (v.ROOT / "running").unlink()
    if not (v.ROOT / "job").exists():
        v.prune(time.time())
        schedule = v.read_state("schedule", "02:00")
        if now.strftime("%H:%M") < schedule or v.read_state("last") == str(now.date()):
            return
        v.write_state("last", str(now.date()))
        v.write_state("job", {"actor": v.SYSTEM, "kind": "Otomatis", "name": ""})
    (v.ROOT / "job").rename(v.ROOT / "running")
    await execute(v.read_state("running"))
    (v.ROOT / "running").unlink()
    (v.ROOT / "progress").unlink(missing_ok=True)


async def main():
    os.umask(0o077)
    while True:
        try:
            if v.configured():
                with v.exclusive():
                    await tick()
        except v.Problem as exc:
            log.warning("%s", exc)
        except Exception as exc:  # noqa: BLE001 - isolate each job without exposing credentials
            log.warning("Backup worker unavailable: %s", type(exc).__name__)
        await asyncio.sleep(5)


if __name__ == "__main__":
    if sys.argv[1:] == ["--restore-once"]:
        os.umask(0o077)
        asyncio.run(restore_once())
    elif sys.argv[1:]:
        raise SystemExit("Unknown backup command")
    else:
        asyncio.run(main())
