"""Database-backed export queue shared by API replicas."""
import asyncio
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel
from sqlalchemy import select, update, or_
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal, get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_today
from app.models.entities import ReportEdition as Edition, ReportFile as File, User
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6 import personnel, personnel_render, editions, report_excel, report_pdf, reports, services
from app.services.audit_service import log_audit

router = APIRouter(prefix="/reports/files")
log = logging.getLogger(__name__)
TYPES = {"zip": "application/zip", "pdf": "application/pdf", "csv": "text/csv",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def now():
    return datetime.now(timezone.utc)


class Export(BaseModel):
    office_id: UUID
    edition_id: UUID | None = None
    date_from: date | None = None
    date_to: date | None = None
    kind: Literal["pdf", "xlsx", "csv"]


def info(job):
    return dict(id=job.id, edition_id=job.edition_id, start=job.start, end=job.end, kind=job.kind,
                state="expired" if job.expires and job.expires <= now() else job.state,
                created=job.created, expires=job.expires, source_state=job.source_state)


async def access(db, ctx, office_id, edition_id):
    doc = await db.get(Edition, edition_id) if edition_id else None
    if edition_id and (not doc or doc.office_id != office_id):
        raise ForbiddenError("Dokumen di luar lokasi")
    office = await editions.location(db, ctx, office_id, payroll=bool(doc and doc.payroll), export=True)
    return office, doc


@router.post("", status_code=202)
async def enqueue(payload: Export, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                  db: AsyncSession = Depends(get_db)):
    office, doc = await access(db, ctx, payload.office_id, payload.edition_id)
    if doc:
        if doc.state == "cancelled" or payload.kind == "csv":
            raise ValidationError("Gunakan PDF atau Excel untuk dokumen yang masih berlaku")
        start, end = doc.start, doc.end
    else:
        start, end = payload.date_from, payload.date_to
        if (not start or not end or end < start or (end-start).days >= 366
                or end > local_today() or payload.kind == "pdf"):
            raise ValidationError("Pilih dokumen untuk PDF atau periode ekspor hingga 366 hari")
    job = File(office_id=office.id, edition_id=payload.edition_id, requester=ctx.user.id,
               start=start, end=end, kind=payload.kind, state="queued", source_state=doc.state if doc else None)
    db.add(job)
    await db.flush()
    await log_audit(db, ctx, action="reports.file_requested", resource_type="report_file",
                    resource_id=job.id, organization_id=office.organization_id, request=request,
                    after={"kind": job.kind, "start": str(start), "end": str(end)})
    result = info(job)
    await db.commit()
    return result


@router.get("")
async def history(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    await access(db, ctx, office_id, None)
    stmt = select(File).where(File.requester == ctx.user.id, File.office_id == office_id, File.personnel_options.is_(None))
    if not editions.report_modes.report_permissions(ctx)["reports.payroll"]:
        stmt = stmt.where(or_(File.edition_id.is_(None), File.edition_id.in_(
            select(Edition.id).where(Edition.payroll.is_(False)))))
    return [info(j) for j in await db.scalars(stmt.order_by(File.created.desc()).limit(100))]


@router.get("/personnel/options")
async def options(organization_id: UUID | None = None, office_id: UUID | None = None,
                  ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    sites = await personnel.locations(db, ctx, organization_id, office_id)
    return list((await personnel.directory(db, ctx, sites)).values())


@router.get("/personnel/history")
async def personnel_history(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    personnel.authorize(ctx)
    stmt = select(File).where(File.requester == ctx.user.id, File.personnel_options.is_not(None))
    return [info(job) for job in await db.scalars(stmt.order_by(File.created.desc()).limit(100))]


@router.post("/personnel/{action}")
async def personnel_export(action: Literal["preview", "export"], payload: personnel.Selection,
                           request: Request, ctx: TenantContext = Depends(get_tenant_context),
                           db: AsyncSession = Depends(get_db)):
    days = payload.days()
    sites = await personnel.locations(db, ctx, payload.organization_id, payload.office_id)
    people = await personnel.directory(db, ctx, sites, payload.employee_ids)
    if not people:
        raise ValidationError("Tidak ada personel dalam cakupan")
    kind = "zip" if payload.kind == "pdf" and len(people) > 1 else payload.kind
    audit = dict(kind=kind, start=str(payload.date_from), end=str(payload.date_to),
                 count=len(people), office_id=str(payload.office_id) if payload.office_id else None)
    if action == "export" and days > reports.MAX_REPORT_RANGE_DAYS:
        job = File(requester=ctx.user.id, office_id=payload.office_id, state="queued", kind=kind,
                   start=payload.date_from, end=payload.date_to, employee_scope=list(map(str, people)),
                   personnel_options={"selection": payload.model_dump(mode="json", exclude={"employee_ids"}),
                                      "sites": list(map(str, sites))})
        db.add(job)
        await db.flush()
        result = info(job)
        await log_audit(db, ctx, action="reports.file_requested", resource_type="report_file",
                        resource_id=job.id, organization_id=payload.organization_id, request=request, after=audit)
    else:
        rows = await personnel.collect(db, ctx, payload, sites, people, preview=action == "preview")
        if action == "preview":
            return dict(count=len(rows), kind=kind, **{
                key: sum(p[key] for p in rows) for key in ("expected", "present", "late", "absent")})
        if len(people) > 1:
            from app.services.independent_review import require_review
            await require_review(db, ctx, "Ekspor personel", payload.office_id or ctx.organization_id,
                                 [payload.model_dump(mode="json"), rows],
                                 f"{len(people)} personel · {payload.date_from} – {payload.date_to}",
                                 org=payload.organization_id)
        content = await asyncio.to_thread(personnel_render.render, payload, rows)
        result = Response(content, media_type=TYPES[kind], headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": f'attachment; filename="kehadiran-{payload.date_from}-{payload.date_to}.{kind}"'})
        await log_audit(db, ctx, action="reports.personnel_export", resource_type="report",
                        organization_id=payload.organization_id, request=request, after=audit)
    await db.commit()
    return result


@router.get("/{job_id}")
async def download(job_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                   db: AsyncSession = Depends(get_db)):
    job = await db.scalar(select(File).where(File.id == job_id, File.requester == ctx.user.id))
    if not job:
        raise ForbiddenError("Berkas tidak tersedia")
    if job.personnel_options:
        selection, _, _ = await personnel.restore(db, ctx, job)
        org = selection.organization_id
    else:
        office, _ = await access(db, ctx, job.office_id, job.edition_id)
        org = office.organization_id
    if not job.personnel_options and job.kind == "xlsx":
        await db.refresh(job, ["employee_scope"])
        if job.employee_scope:
            await check_people(db, ctx, job.employee_scope)
    if info(job)["state"] != "ready":
        raise ConflictError("Berkas belum siap atau kedaluwarsa")
    await db.refresh(job, ["content", "state", "expires"])
    if not job.content or info(job)["state"] != "ready":
        raise ConflictError("Berkas kedaluwarsa")
    if job.personnel_options or job.kind in ("xlsx", "pdf"):
        from hashlib import sha256
        from app.services.independent_review import require_review
        await require_review(db, ctx, "Unduh laporan", job.id, [job.expires, sha256(job.content).hexdigest()],
                             f"{job.kind} · {job.start} – {job.end}", org=org)
    response = Response(content=job.content, media_type=TYPES[job.kind], headers={
        "Cache-Control": "private, no-store",
        "Content-Disposition": f'attachment; filename="laporan-{job.id}.{job.kind}"'})
    await log_audit(db, ctx, action="reports.file_downloaded", resource_type="report_file",
                    resource_id=job.id, organization_id=org, request=request)
    await db.commit()
    return response


async def check_people(db, ctx, people):
    from app.models.entities import Employee
    ids = [UUID(key) for key in people]
    for offset in range(0, len(ids), 5000):
        group = set(ids[offset:offset+5000])
        allowed = await db.scalars(services.report_employee_ids(ctx).where(Employee.id.in_(group)))
        if group != set(allowed):
            raise ForbiddenError("Cakupan personel telah berubah")


async def build(db, job):
    user = await db.get(User, job.requester)
    if not user or not user.is_active:
        raise ForbiddenError("Akun tidak aktif")
    ctx = await get_tenant_context(user, db)
    if job.personnel_options:
        selection, sites, people = await personnel.restore(db, ctx, job)
        rows = await personnel.collect(db, ctx, selection, sites, people)
        return await asyncio.to_thread(personnel_render.render, selection, rows), list(map(str, people))
    office, doc = await access(db, ctx, job.office_id, job.edition_id)
    if doc:
        await db.refresh(doc, ["snapshot", "history", "state"])
        if job.source_state != doc.state:
            raise ConflictError("Dokumen berubah. Minta ekspor ulang.")
        data = doc.snapshot or await editions.collect(db, ctx, office, job.start, job.end, doc.payroll)
        if doc.state == "cancelled":
            raise ConflictError("Dokumen dibatalkan")
        if job.kind == "pdf":
            return await asyncio.to_thread(report_pdf.render, data, editions.number(doc), doc.history,
                                           doc.payroll, office.organization_id), []
        payload = dict(data["report"], generated_at=now())
    else:
        payload = await services.report_payload(db, ctx, date_from=job.start, date_to=job.end,
            group_by="day", organization_id=office.organization_id, office_id=office.id,
            include_detail=job.kind == "xlsx")
        if payload.get("detail"):
            for entry in payload["detail"]["entries"]:
                entry.pop("payroll", None)
    if job.kind == "csv":
        return reports.attendance_csv(payload).encode(), []
    filters = {"Lokasi": data["office"] if doc else office.name,
               "Dokumen": editions.number(doc) if doc else "Rekap operasional",
               "Status": ("Diterbitkan" if any(e["action"] == "publish" for e in doc.history) else "DRAF") if doc else None}
    people = [p["id"] for p in payload["detail"]["people"]]
    await check_people(db, ctx, people)
    return await asyncio.to_thread(report_excel.render, payload, filters), people


async def run_once(factory=AsyncSessionLocal):
    async with factory() as db, db.begin():
        await db.execute(update(File).where(File.state == "ready", File.expires <= now())
                         .values(content=None, employee_scope=[], state="expired"))
        job = await db.scalar(select(File).where(or_(File.state == "queued",
            (File.state == "processing") & (File.started < now()-timedelta(minutes=30))))
            .order_by(File.created).limit(1).with_for_update(skip_locked=True))
        if not job:
            return False
        job.state, job.started = "processing", now()
        job_id, lease = job.id, job.started
    try:
        async with factory() as db:
            content, people = await build(db, await db.get(File, job_id))
        values = dict(state="ready", content=content, employee_scope=people, expires=now()+timedelta(hours=24))
    except (OperationalError, ConnectionError, TimeoutError):
        # Preserve the committed processing lease for bounded retry after an outage.
        # A concurrent owner cannot finalize over a newer lease.
        raise
    except Exception:
        log.error("Ekspor gagal")
        values = dict(state="failed", content=None)
    async with factory() as db, db.begin():
        await db.execute(update(File).where(File.id == job_id, File.started == lease,
                                           File.state == "processing").values(**values))
    return True


async def run_periodically():
    while True:
        try:
            if await run_once():
                continue
        except Exception:
            log.exception("Pemeriksaan antrean laporan gagal")
        await asyncio.sleep(5)

