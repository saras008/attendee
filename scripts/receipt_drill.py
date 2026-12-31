"""Invoked only inside the temporary source copy of test-isolated.sh --receipt-drill."""

import asyncio
import base64
import io
import os
import re
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import asyncpg
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.backups import vault
from app.backups.receipts import wait_replay
from app.backups.reconcile import reconcile
from tests.disposable import attest, check_target


async def check_retry(url):
    # Load the same synthetic settings and models as the API fixture.
    from tests import conftest  # noqa: F401  # isort: skip

    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.exceptions import ConflictError
    from app.guard.schemas import SosEventRequest
    from app.guard.service import create_sos
    from app.models.entities import SosEvent

    engine = create_async_engine(url.set(database="recovered"))
    try:
        async with AsyncSession(engine) as db:
            original = (await db.scalars(select(SosEvent))).one()
            ctx = SimpleNamespace(
                employee_id=original.employee_id,
                organization_id=original.organization_id,
                can_access_office=lambda org, office: (
                    (org, office) == (original.organization_id, original.office_id)
                ),
            )
            payload = SosEventRequest.model_validate(original, from_attributes=True)
            row, duplicate = await create_sos(db, ctx, payload)
            if not duplicate or row.id != original.id:
                raise RuntimeError("Unexpected retry result")
            try:
                await create_sos(db, ctx, payload.model_copy(update={"latitude": 0.0}))
            except ConflictError:
                print("PASS restored SOS reuses original ID and rejects altered retry")
            else:
                raise RuntimeError("Altered retry accepted")
    finally:
        await engine.dispose()


async def drill():
    engine = create_async_engine(os.environ["DATABASE_URL"])
    marker = os.environ["FIXTURE_DB_MARKER"]
    check_target(os.environ["APP_ENV"], engine.url, marker)
    cid = os.environ["DRILL_CONTAINER"]
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("Unknown container")
    vault.ROOT = Path.cwd()
    os.environ["DATABASE_BACKUP_KEY"] = base64.b64encode(os.urandom(32)).decode()

    def run(*args, data=None):
        return subprocess.run(
            ["docker", "exec", "-i", "-u", "postgres", cid, *args],
            input=data,
            stdout=subprocess.PIPE,
            check=True,
            timeout=90,
        ).stdout

    def restore(port, name):
        raw = run("pg_dump", "-p", str(port), "-Fc", "--no-owner", "--no-acl", "attendance_test")
        verified = io.BytesIO()
        with tempfile.TemporaryFile() as archive:
            vault.encrypt(io.BytesIO(raw), archive, int(time.time()), len(raw))
            vault.decrypt(archive, verified)
        run("createdb", "-T", "template0", name)
        run(
            "pg_restore",
            "--exit-on-error",
            "--no-owner",
            "--no-acl",
            "-d",
            name,
            data=verified.getvalue(),
        )

    async with engine.begin() as conn:
        await attest(conn, marker)
        await conn.execute(
            text("CREATE TABLE alembic_version(version_num varchar(32) PRIMARY KEY)")
        )
        await conn.execute(text("INSERT INTO alembic_version VALUES ('fixture')"))
    restore(5432, "older")
    async with engine.begin() as conn:
        await attest(conn, marker)
        await conn.execute(
            text("""INSERT INTO attendance_sync_batches
            (id,organization_id,employee_id,batch_id,received_at,processing_status,item_count,item_results)
            SELECT gen_random_uuid(),organization_id,employee_id,'synthetic',now(),'completed',1,
            '[{"status":"pending_review"}]'::json FROM sos_events LIMIT 1""")
        )
    async with engine.connect() as conn:
        await asyncio.wait_for(wait_replay(conn, "receipt_drill"), timeout=20)
    await engine.dispose()
    restore(5433, "recovered")

    async def connect(name):
        return await asyncpg.connect(
            host=engine.url.host,
            port=engine.url.port,
            user=engine.url.username,
            password=engine.url.password,
            database=name,
        )

    live = await connect("attendance_test")
    try:
        for name, altered in [("older", False), ("recovered", True), ("recovered", False)]:
            candidate = await connect(name)
            try:
                async with live.transaction(), candidate.transaction():
                    if altered:
                        await candidate.execute("UPDATE sos_events SET note='altered'")
                    await reconcile(live, candidate)
                    if altered or name == "older":
                        raise RuntimeError("Unsafe cutover")
                    for table in ("attendance_sync_batches", "sos_events"):
                        if await candidate.fetchval(f"SELECT count(*) FROM {table}") != 1:
                            raise RuntimeError("Unexpected receipt count")
                    print("PASS standby replay, encrypted backup, recovery and reconciliation")
            except vault.Problem as problem:
                expected = "sos_events" if altered else "attendance_sync_batches"
                if (name == "recovered" and not altered) or expected not in str(problem):
                    raise
                print("PASS blocked cutover:", expected)
            finally:
                await candidate.close()
    finally:
        await live.close()
    await check_retry(engine.url)


if __name__ == "__main__":
    asyncio.run(drill())
