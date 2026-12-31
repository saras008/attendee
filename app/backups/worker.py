"""Run via python -m app.backups.worker on a dedicated worker."""

import asyncio
import logging
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image
from sqlalchemy import delete, select, update

from app.core.database import AsyncSessionLocal as Session
from app.models.entities import PhotoBackup as Job
from app.models.entities import User
from app.permissions.dependencies import get_tenant_context
from app.phase6.photos import storage
from app.services.audit_service import log_audit
from app.services.storage_profile_service import get_active_target

from .api import guard, target_for, validate
from .archive import Part, fetch
from .scope import cfg, now

log = logging.getLogger(__name__)
TERMINAL = ("failed", "cancelled", "deleted", "expired")


async def claim():
    async with Session.begin() as db:
        await guard(db)
        await db.execute(
            update(Job)
            .where(Job.state == "processing", Job.heartbeat < now() - timedelta(minutes=30))
            .values(state="queued")
        )
        active = list(
            await db.scalars(select(Job.organization_id).where(Job.state == "processing"))
        )
        if len(active) >= cfg.backup_workers:
            return
        busy = {org for org in active if active.count(org) >= cfg.backup_org_workers}
        j = await db.scalar(
            select(Job)
            .where(Job.state == "queued", Job.organization_id.not_in(busy), Job.expires > now())
            .order_by(Job.created)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if j:
            j.state = "processing"
            j.heartbeat = now()
            return j


class LostLease(Exception):
    pass


async def save(j, **changes):
    changes["heartbeat"] = now()
    async with Session.begin() as db:
        res = await db.execute(
            update(Job)
            .where(
                Job.id == j.id,
                Job.state == "processing",
                Job.heartbeat == j.heartbeat,
                Job.expires > now(),
            )
            .values(**changes)
        )
        if not res.rowcount:
            raise LostLease()
        if "state" in changes:
            await log_audit(
                db,
                None,
                organization_id=j.organization_id,
                actor_id=j.requester,
                action="backup." + changes["state"],
                resource_type="photo_backup",
                resource_id=j.id,
                after={"parts": len(j.parts), "failures": len(changes.get("failures", j.failures))},
            )
    for k, v in changes.items():
        setattr(j, k, v)


async def check(db, j):
    user = await db.get(User, j.requester)
    return await validate(db, await get_tenant_context(user, db), j)


async def retrieve(target, row):
    for attempt in range(cfg.backup_retries + 1):
        try:
            return await asyncio.to_thread(fetch, target, row)
        except (ValueError, Image.DecompressionBombError, Image.UnidentifiedImageError):
            return None
        except (OSError, ClientError, BotoCoreError):
            if attempt == cfg.backup_retries:
                return None
            await asyncio.sleep(2**attempt)


async def remove(db, p):
    target = await target_for(db, p)
    await asyncio.to_thread(storage.remove, target, p["key"])


async def commit_part(j, part, target, cursor, failures, total):
    meta = await asyncio.to_thread(part.finish)
    if sum(x["size"] for x in j.parts) + meta["size"] > cfg.backup_total_bytes:
        raise ValueError("Batas total")
    pending = {
        "key": f"backups/{j.organization_id}/{j.id}/{uuid4()}/part-{len(j.parts) + 1:03}.zip",
        "profile": str(target.profile_id) if target.profile_id else None,
    }
    await save(j, pending=pending)
    await asyncio.to_thread(part.upload, target, pending["key"])
    try:
        await save(
            j,
            parts=[*j.parts, {**pending, **meta}],
            cursor_index=cursor,
            failures=list(failures),
            pending=None,
            progress=min(99, cursor * 100 // total),
        )
    except LostLease:
        # Cancellation can race an in-flight upload after cleanup has run.
        await asyncio.to_thread(storage.remove, target, pending["key"])
        raise
    part.path.unlink()


async def build(j, root):
    async with Session() as db:
        rows = await check(db, j)
        target = await get_active_target(db)
        if target.backend != "s3":
            raise ValueError("R2")
        if j.pending:
            await remove(db, j.pending)
            await save(j, pending=None)
        sources = {p: await target_for(db, {"profile": p}) for p in {r["profile"] for r in rows}}
    failures = list(j.failures)
    part = None
    try:
        for start in range(j.cursor_index, len(rows), cfg.backup_parallel):
            if j.expires <= now():
                raise LostLease()
            batch = rows[start : start + cfg.backup_parallel]
            results = await asyncio.gather(*(retrieve(sources[r["profile"]], r) for r in batch))
            for i, (row, result) in enumerate(zip(batch, results), start):
                if part is None:
                    part = Part(root / "part.zip", len(j.parts) + 1, j.options["selection"])
                if not await asyncio.to_thread(part.add, row, result):
                    await commit_part(j, part, target, i, failures, len(rows))
                    part = Part(root / "part.zip", len(j.parts) + 1, j.options["selection"])
                    await asyncio.to_thread(part.add, row, result)
                if not result:
                    failures.append(row["id"])
            if (now() - j.heartbeat).total_seconds() > 3:
                await save(j, progress=min(99, (start + len(batch)) * 100 // len(rows)))
        if part and part.count:
            await commit_part(j, part, target, len(rows), failures, len(rows))
    finally:
        if part:
            part.zip.close()
    async with Session() as db:
        await check(db, j)
    await save(
        j,
        state="confirm" if failures else "ready",
        progress=100,
        failures=failures,
        expires=min(j.expires, now() + timedelta(hours=24)),
    )


async def run():
    j = await claim()
    if not j:
        return False
    try:
        with TemporaryDirectory() as root:
            await build(j, Path(root))
    except LostLease:
        pass
    except Exception as exc:  # noqa: BLE001 - isolate a failed job and redact provider details
        log.warning("Backup %s failed (%s)", j.id, type(exc).__name__)
        await save(j, state="failed")
    return True


async def cleanup():
    async with Session.begin() as db:
        await db.execute(
            update(Job)
            .where(Job.expires <= now(), Job.state.not_in(TERMINAL))
            .values(state="expired")
        )
        jobs = list(
            await db.scalars(
                select(Job)
                .where(Job.state.in_(TERMINAL), Job.progress != -1)
                .order_by(Job.heartbeat.asc().nulls_first())
                .limit(20)
                .with_for_update(skip_locked=True)
            )
        )
        for j in jobs:
            j.parts = [{k: v for k, v in p.items() if k != "password"} for p in j.parts]
            try:
                for p in j.parts + ([j.pending] if j.pending else []):
                    await remove(db, p)
            except Exception:  # noqa: BLE001 - preserve the cleanup record for the next pass
                j.heartbeat = now()
                log.warning("Cleanup pending for backup %s", j.id)
                continue
            j.parts = []
            j.pending = None
            j.progress = -1
        await db.execute(
            delete(Job).where(Job.created < now() - timedelta(days=90), Job.progress == -1)
        )


async def loop(task, delay):
    while True:
        try:
            if await task():
                continue
        except Exception as exc:  # noqa: BLE001 - keep the worker alive across service outages
            log.warning("Backup worker %s", type(exc).__name__)
        await asyncio.sleep(delay)


async def main():
    await asyncio.gather(loop(cleanup, 15), *(loop(run, 2) for _ in range(cfg.backup_workers)))


if __name__ == "__main__":
    asyncio.run(main())
