"""Run from project root via python -m scripts.database_roles_drill. Synthetic data only."""

import asyncio
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import asyncpg
from sqlalchemy.ext.asyncio import create_async_engine

from app.security import database_roles as roles
from tests.disposable import attest, check_target


def docker(*args, env=None, data=None):
    return subprocess.run(
        ["docker", *args], env=env, input=data, check=True, stdout=subprocess.PIPE, timeout=240
    ).stdout


def require(result, reason):
    if not result:
        raise RuntimeError(reason)


async def deny(db, sql):
    try:
        await db.execute(sql)
    except asyncpg.InsufficientPrivilegeError:
        return
    raise RuntimeError("Unexpected database rights")


async def run(cid, admin_pwd):
    marker = secrets.token_hex(16)
    address = docker("port", cid, "5432").decode().strip()
    require(re.fullmatch(r"127\.0\.0\.1:\d+", address), "Unexpected database endpoint")
    port = int(address.split(":")[1])
    kwargs = {"host": "127.0.0.1", "port": port, "database": "attendance_test"}
    admin = await asyncpg.connect(**kwargs, user="postgres", password=admin_pwd)
    await admin.execute(f"COMMENT ON DATABASE attendance_test IS 'disposable:{marker}'")
    dsns = {
        role: f"postgresql+asyncpg://{role}:{secret}@{address}/attendance_test"
        for role, secret in {"postgres": admin_pwd, **roles.passwords()}.items()
    }
    engine = create_async_engine(dsns["postgres"])
    check_target("test", engine.url, marker)
    async with engine.begin() as conn:
        await attest(conn, marker)
    await engine.dispose()
    env = {
        "PATH": os.environ["PATH"],
        "APP_ENV": "test",
        "DATABASE_URL": dsns[roles.MIGRATION],
        "REDIS_URL": "redis://127.0.0.1:1/0",
        "SECRET_KEY": secrets.token_hex(32),
        "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_hex(32),
    }
    os.environ["DATABASE_URL"] = dsns["postgres"]
    await roles.main("prepare")
    # Never read a project .env from a disposable migration subprocess.
    with tempfile.TemporaryDirectory() as work:
        for folder in ("app", "migrations"):
            shutil.copytree(
                folder, Path(work, folder), ignore=shutil.ignore_patterns(".env*", "__pycache__")
            )
        shutil.copy("alembic.ini", work)
        for cmd in (("alembic", "upgrade", "head"), ("app.bootstrap",)):
            await asyncio.to_thread(
                subprocess.run,
                [sys.executable, "-m", *cmd],
                check=True,
                env=env,
                cwd=work,
                timeout=300,
            )
    await roles.main("grant")
    await roles.main("prepare")
    await roles.main("grant")
    print("Fresh migration, bootstrap and idempotent provisioning OK", flush=True)
    sessions = {}
    try:
        for name in (roles.API, roles.MONITOR, roles.WORKER, roles.BACKUP):
            db = await asyncpg.connect(**kwargs, user=name, password=roles.passwords()[name])
            sessions[name] = db
            await deny(db, "CREATE TABLE public.unexpected_role_table (id integer)")
            await deny(db, "SET ROLE attendance_migration")
            await deny(db, "TRUNCATE users")
            await deny(db, "UPDATE alembic_version SET version_num=version_num WHERE false")
        api = sessions[roles.API]
        await deny(api, "SET ROLE attendance_office_reader")
        await deny(api, "DELETE FROM audit_logs WHERE false")
        await deny(api, "ALTER TABLE public.users ADD COLUMN unexpected integer")
        require(await api.fetchval("SELECT count(*) FROM users") == 1, "Login inaccessible")
        require(
            not await api.fetchval(
                "SELECT attendance_control.replayed('offline',pg_current_wal_insert_lsn())"
            ),
            "Absent replica accepted",
        )
        await api.execute("UPDATE organizations SET name='synthetic' WHERE code='GRM'")
        await deny(sessions[roles.MONITOR], "SELECT * FROM users")
        await deny(sessions[roles.MONITOR], "DELETE FROM policy_notices WHERE false")
        await sessions[roles.MONITOR].execute("SELECT * FROM storage_profiles LIMIT 1")
        await sessions[roles.MONITOR].execute("SELECT id FROM policy_notices LIMIT 1")
        await deny(sessions[roles.WORKER], "UPDATE users SET is_active=false WHERE false")
        await sessions[roles.WORKER].execute(
            "UPDATE report_files SET state=state WHERE false; SELECT * FROM report_files FOR UPDATE"
        )
        await deny(sessions[roles.BACKUP], "DELETE FROM users WHERE false")
        await sessions[roles.BACKUP].execute("SELECT attendance_control.receiving('offline')")
        print("Service role positive and negative checks OK", flush=True)
        pg_env = {**os.environ, "PGPASSWORD": roles.passwords()[roles.BACKUP]}
        dump = docker(
            "exec",
            "-e",
            "PGPASSWORD",
            cid,
            "pg_dump",
            "-h",
            "127.0.0.1",
            "-U",
            roles.BACKUP,
            "-Fc",
            "--enable-row-security",
            "--no-acl",
            "--no-owner",
            "attendance_test",
            env=pg_env,
        )
        await admin.execute("CREATE DATABASE role_candidate TEMPLATE template0")
        docker(
            "exec",
            "-i",
            "-u",
            "postgres",
            cid,
            "pg_restore",
            "--no-owner",
            "--no-acl",
            "--exit-on-error",
            "-d",
            "role_candidate",
            data=dump,
        )
        candidate_args = {**kwargs, "database": "role_candidate"}
        candidate = await asyncpg.connect(**candidate_args, user="postgres", password=admin_pwd)
        async with candidate.transaction():
            await roles.grant(candidate)
        await candidate.close()
        restored = await asyncpg.connect(
            **candidate_args, user=roles.API, password=roles.passwords()[roles.API]
        )
        require(
            await restored.fetchval("SELECT count(*) FROM organizations WHERE name='synthetic'")
            == 1,
            "Backup dropped data",
        )
        await deny(restored, "ALTER TABLE public.users ADD COLUMN unexpected integer")
        await restored.close()
        print("Logical dump, restore, grants and API data check OK", flush=True)
    finally:
        for db in sessions.values():
            await db.close()
        await admin.close()


def main():
    for name in roles.LOGINS:
        os.environ[name.upper() + "_PASSWORD"] = secrets.token_hex(32)
    admin_pwd = secrets.token_hex(32)
    cid = (
        docker(
            "run",
            "--rm",
            "-d",
            "--pull=never",
            "--tmpfs",
            "/var/lib/postgresql/data:rw",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=attendance_test",
            "-p",
            "127.0.0.1::5432",
            "postgis/postgis:16-3.4",
            env={**os.environ, "POSTGRES_PASSWORD": admin_pwd},
        )
        .decode()
        .strip()
    )
    require(re.fullmatch("[0-9a-f]{64}", cid), "Unknown disposable database")
    try:
        docker(
            "exec",
            cid,
            "sh",
            "-ec",
            "until pg_isready -h 127.0.0.1 -U postgres -d attendance_test >/dev/null; do sleep 1; done",
        )
        asyncio.run(run(cid, admin_pwd))
    finally:
        docker("stop", "-t", "2", cid)


if __name__ == "__main__":
    main()
