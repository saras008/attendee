"""Run independently with python -m app.phase6.photos.worker."""

import asyncio
import logging
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import func, select, update

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal as Session
from app.models.entities import PhotoExport as Job
from app.models.entities import User
from app.permissions.dependencies import get_tenant_context
from app.services.attendance_evidence_service import prune_expired_evidence
from app.services.audit_service import log_audit
from app.services.storage_profile_service import get_active_target, get_target_for_profile_id

from . import render, storage
from .api import guard, validate
from .scope import Evidence, now

cfg = get_settings()
log = logging.getLogger(__name__)


async def claim():
    async with Session.begin() as db:
        await guard(db)
        await db.execute(
            update(Job)
            .where(Job.state == "processing", Job.heartbeat < now() - timedelta(minutes=30))
            .values(state="failed")
        )
        active = list(
            await db.scalars(select(Job.organization_id).where(Job.state == "processing"))
        )
        if len(active) >= cfg.photo_workers:
            return
        busy = {k for k in active if active.count(k) >= cfg.photo_org_workers}
        j = await db.scalar(
            select(Job)
            .where(Job.state == "queued", Job.organization_id.not_in(busy))
            .order_by(Job.created)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
        if j:
            j.state = "processing"
            j.heartbeat = now()
            return j


async def check(db, j):
    user = await db.get(User, j.requester)
    ctx = await get_tenant_context(user, db)
    return await validate(db, ctx, j)


async def touch(j, **values):
    stamp = now()
    async with Session.begin() as db:
        updated = await db.execute(
            update(Job)
            .where(Job.id == j.id, Job.state == "processing", Job.heartbeat == j.heartbeat)
            .values(heartbeat=stamp, **values)
        )
        if not updated.rowcount:
            raise RuntimeError("Lease ended")
    j.heartbeat = stamp


async def build(j, root, uploaded):
    async with Session() as db:
        _, _, meta, rows, assets, _, logo = await check(db, j)
        target = await get_active_target(db)
        sources = {
            k: await get_target_for_profile_id(db, k)
            for k in {a.storage_profile_id for a, _ in assets.values()}
        }
    omitted = set(j.options.get("omit", []))
    images = {}
    failures = []
    labels = {
        key: f"{r['day']} · {r['line']} · {r['duty'][:8]} · {kind}"
        for r in rows
        for key, kind in zip(r["photos"], ("Masuk", "Pulang"))
        if key
    }

    async def fetch(key):
        a, expires = assets[key]
        for attempt in range(cfg.photo_retries + 1):
            if expires <= now():
                raise ValueError("Expired")
            try:
                source = sources[a.storage_profile_id]
                data = (
                    await asyncio.to_thread(storage.read, source, a.storage_key + ".preview.jpg")
                    if a.thumbnail_ready
                    else await asyncio.to_thread(
                        storage.thumbnail,
                        await asyncio.to_thread(storage.read, source, a.storage_key),
                    )
                )
                path = root / (key + ".jpg")
                path.write_bytes(data)
                images[key] = path
                return
            except (OSError, BotoCoreError, ClientError, ValueError):
                if attempt == cfg.photo_retries:
                    failures.append({"key": key, "label": labels[key]})
                else:
                    await asyncio.sleep(2**attempt)

    keys = [k for k in assets if k not in omitted]
    for i in range(0, len(keys), cfg.photo_parallel):
        await asyncio.gather(*(fetch(k) for k in keys[i : i + cfg.photo_parallel]))
        if i % (cfg.photo_parallel * 10) == 0:
            await touch(j, progress=int(70 * i / len(keys)))
    if failures:
        await touch(j, state="confirm", failures=failures)
        return
    qr = None
    if j.edition_id:
        if not cfg.photo_verify_configured:
            raise ValueError("PHOTO_VERIFY_URL")
        qr = cfg.photo_verify_url.rstrip("/") + "/" + str(j.id)
    meta["copy"] = bool(j.edition_id and any("Foto kedaluwarsa" in r["missing"] for r in rows))
    meta["created"] = j.created.date().isoformat()
    files = []

    async def draw(line, batch, summary=False):
        n = len(files) + 1
        path = root / f"{n:04}-{line}.pdf"
        number = f"ATT/{j.id}/{n:04}"
        await asyncio.to_thread(
            render.pdf, path, dict(meta, line=line), batch, images, number, qr, logo, summary
        )
        if path.stat().st_size + 1024 > render.LIMIT:
            path.unlink()
            count = len({r["person"] for r in batch})
            if count <= 1 or summary:
                raise ValueError("Oversize PDF")
            for _, sub in render.groups(batch, count // 2):
                await draw(line, sub)
        else:
            files.append(path)

    await draw("Ringkasan", rows, True)
    for line, batch in render.groups(rows, cfg.photo_pdf_people):
        await draw(line, batch)
        await touch(j, progress=80)
    parts = []
    for i, batch in enumerate(render.packages(files)):
        await touch(j, progress=90)
        path = root / f"{i}.zip"
        password = await asyncio.to_thread(render.archive, batch, path)
        key = f"reports/{j.organization_id}/{j.id}/{uuid4()}.zip"
        # Record each pending key before upload so a crashed process leaves a cleanup trail.
        pending = {"key": key, "profile": str(target.profile_id) if target.profile_id else None}
        await touch(
            j, parts=[{"key": p["key"], "profile": p["profile"]} for p in parts] + [pending]
        )
        uploaded.append((target, key))
        with path.open("rb") as f:
            await asyncio.to_thread(storage.write, target, key, f)
        parts.append(
            {
                "key": key,
                "size": path.stat().st_size,
                "profile": str(target.profile_id) if target.profile_id else None,
                "password": storage.cipher().encrypt(password.encode()).decode(),
            }
        )
        path.unlink()
    async with Session.begin() as db:
        current = await db.get(Job, j.id, with_for_update=True)
        if current.state != "processing" or current.heartbeat != j.heartbeat:
            raise RuntimeError("Lease ended")
        await check(db, current)
        current.expires = min([now() + timedelta(hours=24)] + [assets[k][1] for k in images])
        if current.expires <= now():
            raise ValueError("Expired")
        current.parts = parts
        current.state = "ready"
        current.progress = 100
        await log_audit(
            db,
            None,
            organization_id=j.organization_id,
            actor_id=j.requester,
            action="reports.photo_ready",
            resource_type="photo_export",
            resource_id=j.id,
            after={"photos": len(images), "parts": len(parts)},
        )
    uploaded.clear()


async def run():
    j = await claim()
    if not j:
        return False
    uploaded = []
    try:
        with TemporaryDirectory() as directory:
            await build(j, Path(directory), uploaded)
    except Exception as exc:  # noqa: BLE001 - isolate failures at the worker boundary
        log.error("Photo export %s failed (%s)", j.id, type(exc).__name__)
        try:
            await touch(j, state="failed")
        except RuntimeError:
            pass
    finally:
        for target, key in uploaded:
            await asyncio.to_thread(storage.remove, target, key)
    return True


async def cleanup():
    async with Session.begin() as db:
        for j in await db.scalars(
            select(Job)
            .where(
                ((Job.state == "ready") & (Job.expires <= now()))
                | (Job.state.in_(("failed", "cancelled")) & (func.json_array_length(Job.parts) > 0))
            )
            .limit(10)
            .with_for_update(skip_locked=True)
        ):
            for part in j.parts:
                t = await get_target_for_profile_id(
                    db, UUID(part["profile"]) if part["profile"] else None
                )
                await asyncio.to_thread(storage.remove, t, part["key"])
            if j.state == "ready":
                j.state = "expired"
            j.parts = []
    async with Session.begin() as db:
        await prune_expired_evidence(db)


async def previews():
    async with Session.begin() as db:
        candidates = await db.scalars(
            select(Evidence)
            .where(
                Evidence.thumbnail_ready.is_(False),
                Evidence.retention_expires_at > now(),
                Evidence.artifact_type.in_(("clock_in_selfie", "clock_out_selfie")),
            )
            .order_by(Evidence.server_received_at.desc())
            .limit(10)
            .with_for_update(skip_locked=True)
        )
        made = False
        for a in candidates:
            try:
                t = await get_target_for_profile_id(db, a.storage_profile_id)
                await asyncio.to_thread(storage.make_thumbnail, t, a.storage_key)
                a.thumbnail_ready = True
                made = True
            except (OSError, BotoCoreError, ClientError, ValueError):
                log.warning("Thumbnail unavailable for %s", a.id)
        return made


async def loop(fn):
    while True:
        try:
            if await fn():
                continue
        except Exception as exc:  # noqa: BLE001 - isolate failures at the worker boundary
            log.error("Photo worker %s: %s", fn.__name__, type(exc).__name__)
        await asyncio.sleep(3)


async def main():
    from reportlab import rl_config

    # JPEG streams are already compressed. Avoid ASCII85 overhead in this process.
    rl_config.useA85 = False
    storage.cipher()
    await asyncio.gather(
        loop(cleanup), loop(previews), *(loop(run) for _ in range(cfg.photo_workers))
    )


if __name__ == "__main__":
    asyncio.run(main())
