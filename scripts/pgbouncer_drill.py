"""Exercise SQLAlchemy's asyncpg driver with two clients and one disposable backend."""

import asyncio
import os
import secrets
import subprocess
import time

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.pgbouncer_fixture import docker, proxy


async def exercise(url):
    engines = [
        create_async_engine(url, pool_size=1, max_overflow=0, pool_pre_ping=True) for _ in range(2)
    ]
    try:
        async with engines[0].begin() as db:
            await db.execute(text("CREATE ROLE test_reader NOLOGIN"))
            await db.execute(text("CREATE TABLE tenant_probe(org text)"))
            await db.execute(text("INSERT INTO tenant_probe VALUES ('a'), ('b')"))
            await db.execute(text("GRANT SELECT ON tenant_probe TO test_reader"))
            await db.execute(text("ALTER TABLE tenant_probe ENABLE ROW LEVEL SECURITY"))
            await db.execute(
                text(
                    "CREATE POLICY scoped ON tenant_probe FOR SELECT TO test_reader "
                    "USING (org = current_setting('attendance.reader_org', true))"
                )
            )
            pid = await db.scalar(text("SELECT pg_backend_pid()"))
        for i in range(8):
            async with engines[i % 2].connect() as db, db.begin():
                assert await db.scalar(text("SELECT pg_backend_pid()")) == pid
                assert await db.scalar(text("SELECT current_user")) == "postgres"
                assert not await db.scalar(
                    text("SELECT current_setting('attendance.reader_org', true)")
                )
                assert not await db.scalar(
                    text("SELECT current_setting('attendance.reader_actor', true)")
                )
                assert not await db.scalar(text("SELECT to_regclass('pg_temp.session_state')"))
                assert await db.scalar(text("SELECT CAST(:n AS integer) + 1"), {"n": i}) == i + 1
                await db.execute(text("SET LOCAL ROLE test_reader"))
                assert await db.scalar(text("SELECT current_user")) == "test_reader"
                rows = text("SELECT org FROM tenant_probe")
                assert (await db.scalars(rows)).all() == []
                org = "ab"[i % 2]
                await db.execute(
                    text("SELECT set_config('attendance.reader_org', :org, true)"), {"org": org}
                )
                assert (await db.scalars(rows)).all() == [org]
                if (i // 2) % 2 == 0:
                    await db.execute(
                        text("SELECT set_config('attendance.reader_actor', 'session', false)")
                    )
                    await db.execute(text("CREATE TEMP TABLE session_state(id integer)"))
                    await db.execute(text("SET ROLE test_reader"))
                else:
                    await db.rollback()
        print(
            "PgBouncer transaction pooling passed, 2 independent clients reused one backend across 8 transactions"
        )
    finally:
        for engine in engines:
            await engine.dispose()


def main():
    marker = secrets.token_hex(16)
    password = secrets.token_hex(24)
    cid = subprocess.check_output(
        [
            "docker",
            "run",
            "--rm",
            "-d",
            "--pull=never",
            "--tmpfs",
            "/var/lib/postgresql/data:rw",
            "-p",
            "127.0.0.1::5432",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=attendance_test",
            "postgres:16-alpine",
        ],
        text=True,
        env={**os.environ, "POSTGRES_PASSWORD": password},
    ).strip()
    try:
        for _ in range(60):
            try:
                docker(
                    "exec",
                    cid,
                    "pg_isready",
                    "-h",
                    "127.0.0.1",
                    "-U",
                    "postgres",
                    "-d",
                    "attendance_test",
                )
                break
            except RuntimeError:
                time.sleep(0.5)
        else:
            raise RuntimeError("Synthetic PostgreSQL did not start")
        docker(
            "exec",
            cid,
            "psql",
            "-U",
            "postgres",
            "-d",
            "attendance_test",
            "-c",
            f"COMMENT ON DATABASE attendance_test IS 'disposable:{marker}'",
        )
        host = docker("port", cid, "5432/tcp")
        settings = {
            "APP_ENV": "test",
            "CAPACITY_CID": cid,
            "FIXTURE_DB_MARKER": marker,
            "DATABASE_URL": f"postgresql+asyncpg://postgres:{password}@{host}/attendance_test",
        }
        with proxy(settings, size=1) as url:
            asyncio.run(exercise(url))
    finally:
        docker("stop", cid)


if __name__ == "__main__":
    main()
