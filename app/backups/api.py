import asyncio
import re
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from sqlalchemy import func, select, text

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, StorageUnavailableError
from app.models.entities import PhotoBackup as Job
from app.permissions.dependencies import get_tenant_context
from app.phase6.photos import storage
from app.phase6.report_modes import report_permissions
from app.services.audit_service import log_audit
from app.services.storage_profile_service import get_active_target, get_target_for_profile_id
from app.services.web_factors import require_export_verification

from .scope import Selection, allowed, cfg, choices, now, prepare

router = APIRouter(prefix="/reports/backups")
DB = Depends(get_db)
CTX = Depends(get_tenant_context)
READY = ("ready", "partial")
HEADERS = {"Cache-Control": "private, no-store"}


async def guard(db):
    await db.execute(text("SELECT pg_advisory_xact_lock(926035)"))


async def audit(db, ctx, j, event, **data):
    await log_audit(
        db,
        ctx,
        organization_id=j.organization_id,
        action="backup." + event,
        resource_type="photo_backup",
        resource_id=j.id,
        after=data,
    )
    await db.commit()


def safe(name):
    return re.sub(r"[^\w-]+", "-", name)[:45].strip("-") or "Foto"


def filename(j, i):
    s = j.options["summary"]
    q = j.options["selection"]
    return f"{safe(s['client'])}_{safe(s['site'])}_{q['start'].replace('-', '')}-{q['end'].replace('-', '')}_{str(j.id)[:8]}_{i + 1:03}.zip"


def visible(ctx, j):
    return j.requester == ctx.user.id and all(
        allowed(ctx, j.organization_id, UUID(site)) for site in j.options["sites"]
    )


async def owned(db, ctx, key):
    j = await db.scalar(
        select(Job).where(Job.id == key, Job.requester == ctx.user.id).with_for_update()
    )
    if not j or not visible(ctx, j):
        raise ForbiddenError("Akses backup ditolak")
    return j


async def validate(db, ctx, j):
    if not visible(ctx, j):
        raise ForbiddenError("Akses backup dicabut")
    rows, _, digest = await prepare(db, ctx, Selection(**j.options["selection"]))
    if digest != j.digest:
        raise ConflictError("Data berubah. Buat ulang backup.")
    return rows


@router.get("/options")
async def options(db=DB, ctx=CTX):
    return {
        "days": cfg.backup_days,
        "sites": [
            {
                "org": o.id,
                "organization": o.name,
                "client": c.id,
                "customer": c.name,
                "office": s.id,
                "site": s.name,
            }
            for o, c, s in await choices(db, ctx)
        ],
    }


@router.post("/preview")
async def preview(q: Selection, db=DB, ctx=CTX):
    rows, summary, digest = await prepare(db, ctx, q)
    if rows:
        target = await get_active_target(db)
        if target.backend != "s3" or not cfg.photo_export_key:
            raise StorageUnavailableError("Siapkan R2 dan kunci enkripsi backup.")
        try:
            storage.cipher()
            await asyncio.to_thread(storage.client(target).head_bucket, Bucket=target.bucket)
        except Exception as exc:
            raise StorageUnavailableError(
                "Penyimpanan R2 tidak tersedia. Periksa konfigurasi."
            ) from exc
    await log_audit(
        db,
        ctx,
        organization_id=q.organization,
        action="backup.preview",
        resource_type="photo_backup",
        after={"count": len(rows)},
    )
    await db.commit()
    return dict(**summary, token=digest)


async def enqueue(db, ctx, q, token, *, retry=False):
    rows, summary, digest = await prepare(db, ctx, q)
    if not rows or digest != token:
        raise ConflictError("Data berubah atau kosong. Periksa ulang filter.")
    if (await get_active_target(db)).backend != "s3" or not cfg.photo_export_key:
        raise StorageUnavailableError("Siapkan R2 dan kunci enkripsi backup.")
    await guard(db)
    existing = await db.scalar(
        select(Job)
        .where(
            Job.requester == ctx.user.id,
            Job.organization_id == q.organization,
            Job.digest == digest,
            Job.state.in_(("queued", "processing", "ready")),
            Job.expires > now(),
        )
        .limit(1)
    )
    if existing:
        await audit(db, ctx, existing, "reuse")
        return {"id": existing.id, "reused": True}
    if (
        await db.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.organization_id == q.organization, Job.state == "queued")
        )
        >= cfg.backup_queue
    ):
        raise ConflictError("Antrean penuh. Coba lagi nanti.")
    deadline = min(
        [now() + timedelta(days=90)]
        + [datetime.fromisoformat(r["expires"]) for r in rows if r["expires"]]
    )
    j = Job(
        organization_id=q.organization,
        requester=ctx.user.id,
        state="queued",
        digest=digest,
        expires=deadline,
        options={
            "selection": q.model_dump(mode="json"),
            "summary": summary,
            "sites": sorted({r["site_id"] for r in rows}),
        },
    )
    db.add(j)
    await db.flush()
    await audit(
        db, ctx, j, "retry" if retry else "create", confirmed=True, selection=j.options["selection"]
    )
    return {"id": j.id, "reused": False}


@router.post("")
async def create(q: Selection, token: str, confirmed: bool = False, db=DB, ctx=CTX):
    if not confirmed:
        raise ForbiddenError("Konfirmasi persetujuan penggunaan data diperlukan.")
    return await enqueue(db, ctx, q, token)


@router.get("")
async def history(db=DB, ctx=CTX):
    if not report_permissions(ctx)["reports.photo_backup"]:
        raise ForbiddenError("Izin backup diperlukan")
    jobs = await db.scalars(
        select(Job)
        .where(Job.requester == ctx.user.id, Job.created > now() - timedelta(days=90))
        .order_by(Job.created.desc())
    )
    result = []
    for j in jobs:
        if not visible(ctx, j):
            continue
        state = (
            "expired"
            if j.expires <= now() and j.state not in ("deleted", "cancelled", "failed")
            else j.state
        )
        result.append(
            {
                "id": j.id,
                "created": j.created,
                "state": state,
                "progress": max(0, j.progress),
                "summary": j.options["summary"],
                "selection": j.options["selection"],
                "failures": len(j.failures),
                "expires": j.expires if state in (*READY, "confirm") else None,
                "parts": [
                    {"name": filename(j, i), "size": p["size"]} for i, p in enumerate(j.parts)
                ]
                if state in READY
                else [],
            }
        )
    return result


@router.post("/{key}/actions/{action}")
async def action(
    key: UUID, action: Literal["delete", "cancel", "partial", "retry"], db=DB, ctx=CTX
):
    j = await owned(db, ctx, key)
    if action == "delete" and j.state in (*READY, "confirm"):
        j.state = "deleted"
    elif action == "cancel" and j.state in ("queued", "processing", "confirm"):
        j.state = "cancelled"
    elif action == "partial" and j.state == "confirm" and j.parts and j.expires > now():
        await validate(db, ctx, j)
        j.state = "partial"
    elif action == "retry" and j.state in ("confirm", "failed", "partial"):
        if j.state == "confirm":
            j.state = "cancelled"
        return await enqueue(db, ctx, Selection(**j.options["selection"]), j.digest, retry=True)
    else:
        raise ConflictError("Status backup sudah berubah")
    if action in ("delete", "cancel"):
        j.parts = [{k: v for k, v in p.items() if k != "password"} for p in j.parts]
    await audit(db, ctx, j, action, failures=len(j.failures))
    return {"state": j.state}


async def ready(db, ctx, key):
    j = await owned(db, ctx, key)
    if j.state not in READY or j.expires <= now():
        raise ConflictError("Backup tidak tersedia")
    await validate(db, ctx, j)
    if j.expires <= now():
        raise ConflictError("Backup kedaluwarsa")
    return j


@router.post("/{key}/passwords")
async def passwords(key: UUID, request: Request, index: int | None = None, db=DB, ctx=CTX):
    if not report_permissions(ctx)["reports.photo_backup"]:
        raise ForbiddenError("Izin backup diperlukan")
    await require_export_verification(db, ctx, request, mandatory=True)
    j = await ready(db, ctx, key)
    result = {
        filename(j, i): storage.cipher().decrypt(p["password"].encode()).decode()
        for i, p in enumerate(j.parts)
        if index is None or index == i
    }
    await audit(db, ctx, j, "reveal", index=index)
    return JSONResponse(result, headers=HEADERS)


@router.get("/{key}/checksums")
async def checksums(key: UUID, db=DB, ctx=CTX):
    j = await ready(db, ctx, key)
    data = "".join(f"{p['sha']}  {filename(j, i)}\n" for i, p in enumerate(j.parts))
    await audit(db, ctx, j, "checksums")
    return Response(data, media_type="text/plain", headers=HEADERS)


async def target_for(db, part):
    t = await get_target_for_profile_id(db, UUID(part["profile"]) if part["profile"] else None)
    if t.backend != "s3":
        raise StorageUnavailableError("Profil R2 tidak tersedia")
    return t


@router.get("/{key}/parts/{index}")
async def download(key: UUID, index: int, db=DB, ctx=CTX):
    j = await ready(db, ctx, key)
    if not 0 <= index < len(j.parts):
        raise ConflictError("Bagian tidak tersedia")
    part = j.parts[index]
    target = await target_for(db, part)
    await audit(db, ctx, j, "download", part=index + 1)
    return StreamingResponse(
        storage.stream(target, part["key"]),
        media_type="application/zip",
        headers={**HEADERS, "Content-Length": str(part["size"])},
    )
