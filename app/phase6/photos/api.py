from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import func, select, text
from starlette.requests import Request
from starlette.responses import StreamingResponse

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import ClientCompany, Office, ReportEdition
from app.models.entities import PhotoExport as Job
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.services.storage_profile_service import get_target_for_profile_id
from app.services.web_factors import require_export_verification

from .scope import Selection, contracts, now, prepare, rights
from .storage import cipher, stream

router = APIRouter(prefix="/reports/photos")
DB = Depends(get_db)
CTX = Depends(get_tenant_context)


async def audit(db, ctx, j, event, **data):
    await log_audit(
        db,
        ctx,
        organization_id=j.organization_id,
        action="reports.photo_" + event,
        resource_type="photo_export",
        resource_id=j.id,
        after=data,
    )
    await db.commit()


@router.get("/notice")
async def notice(db=DB, ctx=CTX):
    jobs = await db.execute(
        select(Job.id, Job.edition_id, Job.expires, Job.state, Office)
        .join(Office, Office.id == Job.office_id)
        .where(
            Job.organization_id == Office.organization_id,
            Job.requester == ctx.user.id,
            ((Job.state == "ready") & (Job.expires > now())) | (Job.state == "confirm"),
        )
        .order_by(Job.heartbeat.desc())
        .limit(10)
    )
    for key, edition, expires, state, site in jobs:
        try:
            _, full = rights(ctx, site)
        except ForbiddenError:
            continue
        if full or not edition:
            return {
                "id": key,
                "office": site.id,
                "organization": site.organization_id,
                "site": site.name,
                "state": state,
                "expires": expires,
            }
    return None


@router.get("/options")
async def options(office: UUID, db=DB, ctx=CTX):
    site = await db.get(Office, office)
    manage, final = rights(ctx, site)
    names = dict(
        (
            await db.execute(
                select(ClientCompany.id, ClientCompany.name).where(
                    ClientCompany.organization_id == site.organization_id,
                    ClientCompany.status == "active",
                )
            )
        ).all()
    )
    return {
        "manage": manage,
        "final": final,
        "contracts": [
            {
                "id": c.id,
                "client": c.client_company_id,
                "name": names[c.client_company_id],
                "line": c.service_line,
                "ref": c.contract_reference,
                "enabled": c.photo_export,
            }
            for c in await contracts(db, site)
            if c.client_company_id in names
        ],
    }


@router.put("/permission/{office}/{contract}")
async def permission(office: UUID, contract: UUID, enabled: bool, db=DB, ctx=CTX):
    site = await db.get(Office, office)
    if not rights(ctx, site)[0]:
        raise ForbiddenError("Hanya HR atau Super Admin")
    c = next((x for x in await contracts(db, site) if x.id == contract), None)
    if not c:
        raise ForbiddenError("Kontrak di luar lokasi")
    from app.services.independent_review import require_review
    await require_review(db, ctx, "Izin ekspor foto", c.id, [office, c.photo_export, enabled],
                         "Aktifkan" if enabled else "Nonaktifkan", org=site.organization_id)
    c.photo_export = enabled
    await log_audit(
        db,
        ctx,
        organization_id=site.organization_id,
        action="reports.photo_permission",
        resource_type="client_service_contract",
        resource_id=c.id,
        after={"enabled": enabled},
    )
    await db.commit()
    return {"enabled": enabled}


async def guard(db):
    await db.execute(text("SELECT pg_advisory_xact_lock(926034)"))


async def capacity(db, org):
    if (
        await db.scalar(
            select(func.count())
            .select_from(Job)
            .where(Job.organization_id == org, Job.state == "queued")
        )
        >= get_settings().photo_queue
    ):
        raise ConflictError("Antrean penuh")


@router.post("")
async def create(q: Selection, confirm: str = "", db=DB, ctx=CTX):
    site, doc, m, rows, assets, digest, _ = await prepare(db, ctx, q)
    try:
        cipher()
    except ValueError as exc:
        raise ConflictError("Kunci ZIP belum dikonfigurasi dengan benar") from exc
    if q.final and not get_settings().photo_verify_configured:
        raise ConflictError("URL verifikasi FINAL belum dikonfigurasi")
    if not confirm:
        return {
            "token": digest,
            "people": len({r["person"] for r in rows}),
            "duties": len(rows),
            "photos": len(assets),
            "missing": sum(r["photos"].count(None) for r in rows),
            "excluded": m["excluded"],
        }
    if confirm != digest:
        raise ConflictError("Data berubah, periksa ulang")
    await guard(db)
    j = await db.scalar(
        select(Job)
        .where(
            Job.office_id == site.id,
            Job.requester == ctx.user.id,
            Job.digest == digest,
            Job.state.in_(("queued", "processing"))
            | ((Job.state == "ready") & (Job.expires > now())),
        )
        .order_by(Job.created.desc())
    )
    if j and (j.failures or j.options.get("omit")):
        j = None
    if not j:
        await capacity(db, site.organization_id)
        from app.services.independent_review import require_review
        await require_review(db, ctx, "Ekspor foto", site.id, [digest, q.model_dump(mode="json")],
                             f"{site.code} · {len(assets)} foto", org=site.organization_id)
        j = Job(
            organization_id=site.organization_id,
            office_id=site.id,
            requester=ctx.user.id,
            edition_id=doc.id if doc else None,
            options=q.model_dump(mode="json"),
            digest=digest,
            state="queued",
        )
        db.add(j)
        await db.flush()
    await audit(
        db,
        ctx,
        j,
        "requested",
        excluded=m["excluded"],
        missing=sum(r["photos"].count(None) for r in rows),
    )
    return {"id": j.id}


@router.get("")
async def history(office: UUID, db=DB, ctx=CTX):
    site = await db.get(Office, office)
    _, full = rights(ctx, site)
    jobs = await db.scalars(
        select(Job)
        .where(
            Job.office_id == office,
            Job.requester == ctx.user.id,
            Job.organization_id == site.organization_id,
        )
        .order_by(Job.created.desc())
        .limit(50)
    )
    return [
        {
            "id": j.id,
            "created": j.created,
            "creator": ctx.user.full_name,
            "client": j.options["client"],
            "end": j.options["end"],
            "start": j.options["start"],
            "service": j.options["service"],
            "final": j.options["final"],
            "state": "expired" if j.expires and j.expires <= now() else j.state,
            "expires": j.expires,
            "progress": j.progress,
            "parts": [p["size"] for p in j.parts] if j.state == "ready" else [],
            "downloads": j.downloads,
            "failures": [v["label"] for v in j.failures],
        }
        for j in jobs
        if full or not j.edition_id
    ]


async def owned(db, ctx, key):
    j = await db.scalar(
        select(Job).where(Job.id == key, Job.requester == ctx.user.id).with_for_update()
    )
    if not j:
        raise ForbiddenError("Ekspor tidak tersedia")
    site = await db.get(Office, j.office_id)
    _, full = rights(ctx, site)
    if site.organization_id != j.organization_id or (j.edition_id and not full):
        raise ForbiddenError("Akses ditolak")
    return j


async def validate(db, ctx, j):
    data = await prepare(db, ctx, Selection.model_validate(j.options))
    if data[5] != j.digest:
        raise ConflictError("Data atau izin berubah. Buat laporan baru.")
    return data


@router.post("/{key}/{action}")
async def change(key: UUID, action: Literal["cancel", "retry", "accept"], db=DB, ctx=CTX):
    await guard(db)
    j = await owned(db, ctx, key)
    if action == "cancel" and j.state in ("queued", "processing", "confirm"):
        j.state = "cancelled"
    elif (action == "retry" and j.state in ("confirm", "failed")) or (
        action == "accept" and j.state == "confirm"
    ):
        if j.parts:
            raise ConflictError("Menunggu pembersihan berkas sementara")
        await validate(db, ctx, j)
        await capacity(db, j.organization_id)
        from app.services.independent_review import require_review
        await require_review(db, ctx, "Ulang ekspor foto", j.id, [j.digest, j.options, action, j.failures],
                             action, org=j.organization_id)
        j.options = {
            **j.options,
            "omit": list(set(j.options.get("omit", [])) | {v["key"] for v in j.failures})
            if action == "accept"
            else [],
        }
        j.state = "queued"
        j.progress = 0
        j.failures = []
    else:
        raise ConflictError("Status berubah")
    await audit(db, ctx, j, action, omitted=len(j.options.get("omit", [])))
    return {"state": j.state}


@router.get("/{key}/parts/{index}")
@router.post("/{key}/parts/{index}")
async def part(key: UUID, index: int, request: Request, db=DB, ctx=CTX):
    reveal = request.method == "POST"
    if reveal:
        await require_export_verification(db, ctx, request, mandatory=True)
    j = await owned(db, ctx, key)
    if j.state != "ready" or not 0 <= index < len(j.parts) or j.expires <= now():
        raise ConflictError("Berkas tidak tersedia")
    await validate(db, ctx, j)
    p = j.parts[index]
    if reveal:
        content = cipher().decrypt(p["password"].encode())
    else:
        target = await get_target_for_profile_id(db, UUID(p["profile"]) if p["profile"] else None)
        content = stream(target, p["key"])
        j.downloads = [*j.downloads, {"at": now().isoformat(), "part": index + 1}]
    if j.expires <= now():
        raise ConflictError("Kedaluwarsa")
    await audit(db, ctx, j, "password" if reveal else "download", part=index + 1)
    if not reveal:
        return StreamingResponse(
            content,
            media_type="application/zip",
            headers={"Cache-Control": "private, no-store", "Content-Length": str(p["size"])},
        )
    return Response(
        content,
        media_type="text/plain",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/verify/{key}")
async def verify(key: UUID, db=DB):
    doc = await db.scalar(
        select(ReportEdition)
        .join(Job, Job.edition_id == ReportEdition.id)
        .where(Job.id == key, Job.state.in_(("ready", "expired")))
    )
    status = "Dicabut"
    if doc:
        if doc.state == "archived":
            status = "Direvisi"
        elif doc.state in ("locked", "published"):
            status = "Berlaku"
    return Response(status, media_type="text/plain", headers={"Cache-Control": "no-store"})
