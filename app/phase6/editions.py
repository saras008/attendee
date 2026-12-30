"""Official office reports are versioned independently of daily operational views."""
from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import undefer

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import (
    AttendanceCorrectionRequest as Correction, AttendanceRecord as A, BkoAssignment as B,
    ClientCompany, ClientServiceContract as Contract, Office, Organization,
    ReportEdition as Edition, ReportOvertimeRequest as OT, RosterAssignment as R,
)
from app.permissions.context import AUDITOR, TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6 import reports, report_modes
from app.services.audit_service import log_audit

router = APIRouter(prefix="/reports/editions")
HR = report_modes.EDITION_HR_ROLES
SITE = report_modes.EDITION_SITE_ROLES
FIELD = report_modes.EDITION_FIELD_ROLES
STEPS = report_modes.EDITION_STEPS


class Period(BaseModel):
    office_id: UUID
    date_from: date
    date_to: date
    payroll: bool = False
    note: str = Field(default="", max_length=350)


class Change(BaseModel):
    action: Literal["cancel", "validate", "submit", "review", "approve", "lock", "publish", "return", "reopen"]
    note: str = Field(default="", max_length=350)
    version: int = Field(ge=1)


async def location(db, ctx, office_id, *, payroll=False, lock=False, export=False):
    rights = report_modes.report_permissions(ctx)
    if (not rights["reports.personal_detail"] or not ctx.roles & (FIELD | {AUDITOR})
            or payroll and not rights["reports.payroll"]
            or export and (not rights["reports.export"] or not ctx.roles & (SITE | {AUDITOR}))):
        raise ForbiddenError("Akses dokumen tidak diizinkan")
    stmt = select(Office).where(Office.id == office_id)
    office = await db.scalar(stmt.with_for_update() if lock else stmt)
    if not office or office.deleted_at or not ctx.can_access_office(office.organization_id, office.id):
        raise ForbiddenError("Lokasi di luar cakupan")
    return office


def event(ctx, action, note):
    return dict(user=str(ctx.user.id), name=ctx.user.full_name, action=action,
                at=datetime.now(timezone.utc).isoformat(), note=note.strip())


def number(doc):
    return f"LAP-{doc.start:%Y%m}-{doc.id.hex[:12].upper()}/R{doc.revision}"


def view(doc, ctx):
    actions = [action for action, (_, roles) in STEPS.get(doc.state, {}).items()
               if ctx.roles & roles and not ctx.is_auditor]
    if doc.state == "reviewed" and doc.history[-1]["user"] == str(ctx.user.id):
        actions = [a for a in actions if a != "approve"]
    return dict(id=doc.id, number=number(doc), state=doc.state, revision=doc.revision,
                start=doc.start, end=doc.end, payroll=doc.payroll, history=doc.history,
                actions=actions, version=len(doc.history),
                export=bool(doc.state != "cancelled" and ctx.roles & (SITE | {AUDITOR}) and report_modes.report_permissions(ctx)["reports.export"]))


def _period_records(office, start, end):
    return (A.office_id == office.id, A.organization_id == office.organization_id,
            A.attendance_date.between(start, end), A.attendance_status.notin_(("rejected", "cancelled")))


def _period_duties(office, start, end):
    active = ("assigned", "checked_in", "checked_out", "completed", "missed")
    return (R.office_id == office.id, R.organization_id == office.organization_id,
            R.duty_date.between(start, end), R.status.in_(active))


async def _collect_blockers(db, office, start, end, payload, entries, payroll):
    blockers = []
    records = _period_records(office, start, end)
    if await db.scalar(select(A.id).where(*records, A.actual_check_in.is_not(None), A.actual_check_out.is_(None))):
        blockers.append("Absen pulang belum lengkap")
    if await db.scalar(select(A.id).where(*records, or_(A.assignment_review_required,
            A.attendance_status == "pending_review", A.approval_status == "pending"))):
        blockers.append("Absensi atau penugasan perlu ditinjau")
    if await db.scalar(select(Correction.id).join(A, A.id == Correction.attendance_record_id)
                       .where(*records, Correction.approval_status == "pending")):
        blockers.append("Koreksi belum diputuskan")
    if (not payload["summary"]["expected"] and not payload["summary"]["on_leave"]) or any(
        e["code"] in ("H", "T", "K") and (not e["start"] or not e["end"]) for e in entries
    ):
        blockers.append("Dasar jadwal belum jelas")
    if any(e["code"] in ("M", "B") for e in entries):
        blockers.append("Masih ada penugasan yang belum dapat dinilai")
    duties = _period_duties(office, start, end)
    active = ("assigned", "checked_in", "checked_out", "completed", "missed")
    other = R.__table__.alias()
    if await db.scalar(select(R.id).join(other, (other.c.employee_id == R.employee_id)
            & (other.c.organization_id == R.organization_id) & (other.c.id != R.id)
            & other.c.status.in_(active) & (other.c.planned_start < R.planned_end)
            & (other.c.planned_end > R.planned_start)).where(*duties)):
        blockers.append("Jadwal personel tumpang tindih")
    if payroll:
        if await db.scalar(select(OT.record_id).join(A, A.id == OT.record_id).where(*records, OT.status == "pending")):
            blockers.append("Lembur belum diputuskan")
        if any(e.get("decision") == "approved" and e.get("payroll") is None for e in entries):
            blockers.append("Lembur perlu diperiksa kembali")
        if any(not (meta or {}).get("confirmed_at") for meta in await db.scalars(
            select(B.metadata_json).join(R, R.bko_assignment_id == B.id)
            .where(*duties, B.office_id == office.id, B.status != "cancelled"))):
            blockers.append("BKO belum dikonfirmasi")
    return blockers


def _collect_warnings(payload):
    warnings = []
    for key, message in (("attendance_rate", "Kehadiran di bawah 90%"),
                         ("punctuality_rate", "Ketepatan waktu di bawah 90%")):
        rate = payload["summary"].get(key)
        if rate is not None and rate < 90:
            warnings.append(message)
    return warnings


async def _active_client_services(db, office, start, end):
    clients = await db.execute(select(ClientCompany.name, Contract.service_line)
        .join(Contract, Contract.client_company_id == ClientCompany.id)
        .where(Contract.office_id == office.id, Contract.organization_id == office.organization_id,
               ClientCompany.organization_id == office.organization_id, Contract.status == "active",
               Contract.start_date <= end, or_(Contract.end_date.is_(None), Contract.end_date >= start))
        .distinct().order_by(ClientCompany.name, Contract.service_line))
    return [f"{name} / {line}" for name, line in clients]


async def collect(db, ctx, office, start, end, payroll):
    payload = await reports.attendance_report(db, ctx, date_from=start, date_to=end, group_by="day",
        organization_id=office.organization_id, office_id=office.id, include_detail=True)
    payload = jsonable_encoder(payload)
    payload.pop("generated_at")
    entries = payload["detail"]["entries"]
    if not payroll:
        for entry in entries:
            entry.pop("payroll", None)
    blockers = await _collect_blockers(db, office, start, end, payload, entries, payroll)
    warnings = _collect_warnings(payload)
    clients = await _active_client_services(db, office, start, end)
    org = await db.get(Organization, office.organization_id)
    # Stabilize ordering when several workers have the same label.
    payload["detail"]["people"].sort(key=lambda p: p["id"])
    return dict(report=payload, organization=org.name, office=office.name,
                clients=clients, warnings=warnings, blockers=blockers)


@router.get("")
async def editions(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    await location(db, ctx, office_id)
    rights = report_modes.report_permissions(ctx)
    stmt = select(Edition).where(Edition.office_id == office_id)
    if not rights["reports.payroll"]:
        stmt = stmt.where(Edition.payroll.is_(False))
    rows = await db.scalars(stmt.order_by(Edition.end.desc(), Edition.revision.desc(), Edition.id))
    return dict(items=[view(d, ctx) for d in rows], create=bool(ctx.roles & SITE),
                payroll=rights["reports.payroll"], export=bool(ctx.roles & (SITE | {AUDITOR}) and rights["reports.export"]))


@router.get("/{doc_id}/checks")
async def checks(doc_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    doc = await db.get(Edition, doc_id, options=[undefer(Edition.snapshot)])
    if not doc or not ctx.roles & (SITE | {AUDITOR}):
        raise ForbiddenError("Tidak dapat memeriksa dokumen")
    office = await location(db, ctx, doc.office_id, payroll=doc.payroll)
    data = doc.snapshot if doc.state in ("locked", "published", "archived") else await collect(
        db, ctx, office, doc.start, doc.end, doc.payroll)
    return dict(blockers=data["blockers"], warnings=data["warnings"], summary=data["report"]["summary"])


async def save(db, ctx, office, doc, action, request):
    await db.flush()
    await log_audit(db, ctx, action="reports.edition_" + action, resource_type="report_edition",
        organization_id=office.organization_id, resource_id=doc.id, request=request,
        after={"number": number(doc), "state": doc.state, "office_id": str(office.id)})
    result = view(doc, ctx)
    await db.commit()
    return result


@router.post("", status_code=201)
async def create(payload: Period, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    if not ctx.roles & SITE:
        raise ForbiddenError("Pembuatan draf tidak diizinkan")
    start, end = reports.resolve_date_range(payload.date_from, payload.date_to)
    office = await location(db, ctx, payload.office_id, payroll=payload.payroll, lock=True)
    if await db.scalar(select(Edition.id).where(Edition.office_id == office.id, Edition.payroll == payload.payroll,
            Edition.start <= end, Edition.end >= start, Edition.state.notin_(("archived", "cancelled")))):
        raise ConflictError("Periode bertumpang tindih dengan dokumen yang ada")
    previous = await db.scalar(select(func.max(Edition.revision)).where(
        Edition.office_id == office.id, Edition.start == start, Edition.end == end, Edition.payroll == payload.payroll))
    doc = Edition(office_id=office.id, start=start, end=end, payroll=payload.payroll, revision=(previous or 0)+1,
                  state="draft", history=[event(ctx, "create", payload.note)], snapshot={})
    db.add(doc)
    return await save(db, ctx, office, doc, "create", request)


@router.post("/{doc_id}")
async def transition(doc_id: UUID, payload: Change, request: Request,
                     ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    site = await db.scalar(select(Edition.office_id).where(Edition.id == doc_id))
    if not site:
        raise ForbiddenError("Dokumen tidak tersedia")
    office = await location(db, ctx, site, lock=True)
    doc = await db.scalar(select(Edition).options(undefer(Edition.snapshot)).where(Edition.id == doc_id).with_for_update())
    action = payload.action
    if doc.payroll and not report_modes.report_permissions(ctx)["reports.payroll"]:
        raise ForbiddenError("Akses payroll diperlukan")
    if payload.version != len(doc.history):
        raise ConflictError("Dokumen telah berubah. Muat ulang.")
    if action not in view(doc, ctx)["actions"]:
        raise ForbiddenError("Transisi tidak diizinkan atau perlu pemeriksa berbeda")
    if action in ("return", "reopen", "cancel") and not payload.note.strip():
        raise ValidationError("Alasan wajib diisi")
    if action in ("validate", "approve", "lock"):
        current = await collect(db, ctx, office, doc.start, doc.end, doc.payroll)
        if current["blockers"]:
            raise ConflictError(" · ".join(current["blockers"]))
        if action != "validate" and current != doc.snapshot:
            raise ConflictError("Data berubah. Kembalikan draf untuk validasi ulang.")
        doc.snapshot = current
    doc.state = STEPS[doc.state][action][0]
    doc.history = [*doc.history, event(ctx, action, payload.note)]
    if action == "return":
        doc.snapshot = {}
    if action == "reopen":
        await log_audit(db, ctx, action="reports.edition_archived", resource_type="report_edition",
                        resource_id=doc.id, organization_id=office.organization_id, request=request,
                        after={"revision": doc.revision})
        doc = Edition(office_id=site, start=doc.start, end=doc.end, payroll=doc.payroll,
                      revision=doc.revision + 1, state="draft", history=[event(ctx, action, payload.note)], snapshot={})
        db.add(doc)
    return await save(db, ctx, office, doc, action, request)

