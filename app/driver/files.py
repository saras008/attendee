"""Contract-scoped timesheets and client service requests. Never mutate payroll."""

from datetime import date, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from app.services.web_factors import require_export_verification
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.outsourcing import effective, entry_policy, is_cutoff
from app.driver.placements import contracts, site_team
from app.driver.policy import require_enabled
from app.driver.portal import client_scope
from app.driver.report_exports import download
from app.driver.schedule import published, shift_bounds
from app.core.release_features import enabled, require
from app.driver.scope import reviewers
from app.driver.trips import context, database
from app.models.entities import AttendanceRecord as Record
from app.models.entities import DriverFile as File
from app.models.entities import (
    Employee,
    Office,
)
from app.models.entities import ReportOvertimeRequest as OT
from app.roster.schemas import BkoAssignmentCreate
from app.services.audit_service import log_audit

router = APIRouter(prefix="/files")


class Draft(BaseModel, extra="forbid"):
    contract: UUID
    end: date


class Case(BaseModel, extra="forbid", str_strip_whitespace=True):
    contract: UUID
    employee: UUID
    kind: Literal["complaint", "replacement", "schedule", "rating"]
    note: str = Field(min_length=3, max_length=500)
    urgent: bool = False
    scores: list[int] | None = None


class Decision(BaseModel, extra="forbid", str_strip_whitespace=True):
    action: Literal["verify", "validate", "confirm", "return", "revise", "review", "close", "correct", "absence", "accept", "assign", "cancel"]
    version: int = Field(ge=1)
    missing_key: str | None = None
    sync_checked: bool = False
    note: str = Field(default="", max_length=500)


def period(contract, end):
    if not is_cutoff(contract, end):
        raise ValidationError("Pilih tanggal cutoff atau tanggal akhir kontrak.")
    day = end
    while day > contract.start_date and not is_cutoff(contract, day - timedelta(days=1)):
        day -= timedelta(days=1)
    return day


async def lock_draft(db, contract_id, *, wait):
    # Worker has read-only contract access. Serialize creation across API and workers.
    key = func.hashtextextended(f"driver-draft:{contract_id}", 0)
    if wait:
        await db.execute(select(func.pg_advisory_xact_lock(key)))
        return True
    return await db.scalar(select(func.pg_try_advisory_xact_lock(key)))


async def uncovered_start(db, c, start, end):
    prior_end = await db.scalar(
        select(File.data["end"].as_string()).where(
            File.organization_id == c.organization_id, File.contract_id == c.id,
            File.kind == "timesheet", File.data["end"].as_string() < str(end),
        ).order_by(File.data["end"].as_string().desc()).limit(1)
    )
    if prior_end:
        start = max(start, date.fromisoformat(prior_end) + timedelta(days=1))
    return start


async def access(db, ctx):
    org = await require_enabled(db, ctx.organization_id)
    if not org.driver_outsourcing:
        raise ForbiddenError("Mode outsourcing belum aktif.")
    today = utcnow().astimezone(ZoneInfo(org.timezone)).date()
    scope = None
    if ctx.is_client_viewer:
        member, allowed = await client_scope(db, ctx, settlement=True)
        role = member.driver_role
    else:
        scope = await reviewers(db, ctx)
        role = "hr" if ctx.user.id in scope.hr else "supervisor"
        allowed = None
    result = {}
    for c, company, office in await db.execute(contracts(org.id)):
        if c.start_date > today:
            continue
        rule = effective(c, today)
        if not rule:
            continue
        if allowed is not None and c.id not in allowed:
            continue
        if role == "supervisor" and scope.contracts.get(str(c.id)) != ctx.user.id:
            continue
        result[c.id] = (c, f"{company} · {office}", rule)
    if not result:
        raise ForbiddenError("Tidak ada kontrak yang dapat diakses.")
    return org, today, role, result


FILE_FEATURES = {
    "timesheet": "client_documents",
    "complaint": "client_complaints",
    "rating": "client_complaints",
    "schedule": "client_requests",
    "replacement": "client_requests",
    "bko": "roster",
}


def visible(item, role):
    if item.kind not in FILE_FEATURES or not enabled(FILE_FEATURES[item.kind]):
        return False
    if role in ("hr", "supervisor"):
        return True
    if item.kind == "timesheet":
        return item.state in ("locked", "superseded") or role == "main" and item.state == "pic"
    return role in ("main", "operations")


def actions(item, role):
    if item.kind == "bko":
        if role == "main" and item.state == "pic":
            return ["accept","return"]
        if role in ("supervisor","hr") and item.state in ("pic","approved"):
            return ["assign","cancel"] if item.state=="approved" else ["cancel"]
        return []
    if item.kind == "timesheet":
        return {
            ("locked", "hr"): ["correct"],
            ("draft", "hr"): ["absence"] if item.data.get("pending_days") else [],
            ("draft", "supervisor"): ["verify", "return"],
            ("hr", "hr"): ["validate", "return"],
            ("pic", "main"): ["confirm", "return"],
            ("returned", "hr"): ["revise"],
        }.get((item.state, role), [])
    return {("open", "supervisor"): ["review"], ("reviewed", "hr"): ["close"]}.get(
        (item.state, role), []
    )


def public(item, role):
    data = dict(item.data)
    data.pop("verified_days", None)
    data.pop("proposal", None)
    data.pop("original", None)
    if role != "hr":
        data.pop("pending_days", None)
        data.pop("estimate", None)
    return dict(
        id=item.id,
        contract=item.contract_id,
        kind=item.kind,
        state=item.state,
        data=data,
        version=len(item.history),
        actions=actions(item, role),
        note=item.history[-1]["note"]
        if role in ("supervisor", "hr") or item.state == "closed"
        else "",
    )


async def save(db, ctx, request, item, action, note="", previous=None):
    entry = dict(action=action, at=utcnow().isoformat(), user=str(ctx.user.id), note=note)
    if previous:
        entry["previous"] = previous
    item.history = [*item.history, entry]
    db.add(item)
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="driver.file_" + action,
        resource_type="driver_file",
        resource_id=item.id,
        organization_id=ctx.organization_id,
        request=request,
        after={
            "state": item.state,
            "version": len(item.history),
            **({"replaces": item.data["replaces"]} if action == "correct" else {}),
        },
    )
    result = dict(id=item.id, state=item.state)
    await db.commit()
    return result


def schedule_label(start, end, zone):
    if not start or not end:
        return "—"
    first, last = start.astimezone(zone), end.astimezone(zone)
    return f"{first:%H:%M}–{last:%H:%M}" + (" (+1)" if last.date() > first.date() else "")


async def scheduled_days(db, c, start, end, worked, verified, zone):
    """Attribute absences only to a placement covering the actual scheduled day."""
    from sqlalchemy import or_

    from app.models.entities import (
        DriverPlacement,
        EmployeeDailyShift,
        LeaveAbsence,
        LeaveRequest,
        RosterAssignment,
    )

    people = {}
    for placement, name in await db.execute(
        select(DriverPlacement, Employee.full_name)
        .join(Employee, Employee.id == DriverPlacement.employee_id)
        .where(
            DriverPlacement.organization_id == c.organization_id,
            Employee.organization_id == c.organization_id,
            DriverPlacement.client_id == c.client_company_id,
            DriverPlacement.applied_at.is_not(None),
            DriverPlacement.start_date <= end,
            or_(DriverPlacement.end_date.is_(None), DriverPlacement.end_date >= start),
        )
    ):
        if str(c.id) not in placement.contract_ids:
            continue
        day = max(start, placement.start_date)
        through = min(end, placement.end_date or end)
        while day <= through:
            people[placement.employee_id, day] = name
            day += timedelta(days=1)
    ids = {k[0] for k in people}
    duties = await db.scalars(
        select(RosterAssignment).where(
            RosterAssignment.organization_id == c.organization_id,
            RosterAssignment.office_id == c.office_id,
            RosterAssignment.service_line == "driver",
            RosterAssignment.employee_id.in_(ids),
            RosterAssignment.status.in_(
                ("assigned", "checked_in", "checked_out", "completed", "missed")
            ),
            RosterAssignment.duty_date.between(start, end),
        )
    )
    windows = {}
    for duty in duties:
        windows.setdefault((duty.employee_id, duty.duty_date), []).append(
            schedule_label(duty.planned_start, duty.planned_end, zone))
    from app.models.entities import Shift

    cells = await db.execute(published(c.organization_id,start,end).where(
        Shift.office_id==c.office_id,EmployeeDailyShift.employee_id.in_(ids)))
    for cell, shift, timezone in cells:
        windows.setdefault((cell.employee_id, cell.work_date), [
            schedule_label(*shift_bounds(cell.work_date, shift, timezone), zone)])
    scheduled = set(windows)
    absences = await db.scalars(
        select(LeaveAbsence).where(
            LeaveAbsence.organization_id == c.organization_id,
            LeaveAbsence.employee_id.in_(ids),
            LeaveAbsence.start_date <= end,
            LeaveAbsence.end_date >= start,
            LeaveAbsence.status == "approved",
        )
    )
    reasons = {}
    for absence in absences:
        day = max(start, absence.start_date)
        while day <= min(end, absence.end_date):
            reasons[absence.employee_id, day] = {"sick": "Sakit", "annual": "Cuti"}.get(
                absence.leave_type, "Izin"
            )
            day += timedelta(days=1)
    scheduled.intersection_update(people)
    reported = set()
    for leave in await db.scalars(select(LeaveRequest).where(
        LeaveRequest.organization_id == c.organization_id,
        LeaveRequest.employee_id.in_(ids),
        LeaveRequest.status == "pending",
        LeaveRequest.leave_type == "sick",
        LeaveRequest.start_date <= end,
        LeaveRequest.end_date >= start,
    )):
        day = max(start, leave.start_date)
        while day <= min(end, leave.end_date):
            reported.add((leave.employee_id, day))
            day += timedelta(days=1)
    pending = {}
    for employee, day in sorted(scheduled - worked - reasons.keys()):
        key = f"{employee}/{day}"
        if (employee, day) in reported:
            raise ConflictError("Selesaikan pengajuan ketidakhadiran sebelum menutup rekap.")
        if key in verified:
            reasons[employee, day] = "Alpa terverifikasi"
        else:
            pending[key] = f"{people[employee, day]} · {day}"
    missing = [
        [
            str(key[1]),
            people[key],
            "—",
            "—",
            0,
            0,
            0,
            "—",
            reasons.get(key, "Belum terverifikasi"),
            "—",
            ", ".join(sorted(windows[key])),
            "—",
        ]
        for key in sorted(scheduled - worked)
    ]
    return len(scheduled), missing, pending


def service_estimate(entries):
    """Hourly IDR, rounded once per statement. Unconfirmed extra time is excluded."""
    total = 0
    for work, candidate, approved, rule in entries:
        if not rule or rule.get("rate") is None or rule.get("overtime_rate") is None:
            return None
        normal = max(0, work - max(candidate, approved))
        total += normal * rule["rate"] + approved * rule["overtime_rate"]
    return (total + 30) // 60 if entries else None


async def snapshot(db, c, start, end, verified=()):
    office = await db.get(Office, c.office_id)
    zone = ZoneInfo(office.timezone)
    from app.models.entities import AttendanceCorrectionRequest as Correction, RosterAssignment

    from app.phase6.driver_overtime import payable
    from app.phase6.overtime_evidence import overlap_exists

    rows = await db.execute(
        select(Record, Employee.full_name, OT, RosterAssignment.bko_assignment_id, overlap_exists(),
               select(Correction.id).where(Correction.organization_id == c.organization_id,
                   Correction.attendance_record_id == Record.id,
                   Correction.approval_status == "approved").exists())
        .join(Employee, Employee.id == Record.employee_id)
        .outerjoin(OT, OT.record_id == Record.id)
        .outerjoin(
            RosterAssignment,
            (RosterAssignment.id == Record.roster_assignment_id)
            & (RosterAssignment.organization_id == c.organization_id),
        )
        .where(
            Record.organization_id == c.organization_id,
            Employee.organization_id == c.organization_id,
            Record.office_id == c.office_id,
            Record.service_line_at_entry == "driver",
            Record.policy_snapshot["driver_contract"].as_string() == str(c.id),
            Record.attendance_date.between(start, end),
            Record.attendance_status.not_in(("rejected", "cancelled")),
        )
        .order_by(Record.attendance_date, Record.employee_id, Record.id)
    )
    lines = []
    worked = set()
    entries = []
    for row, name, ot, bko, overlap, corrected in rows:
        worked.add((row.employee_id, row.attendance_date))
        if (
            not row.actual_check_in
            or not row.actual_check_out
            or row.check_in_status != "accepted"
            or row.check_out_status != "accepted"
            or row.approval_status in ("pending", "rejected")
            or row.assignment_review_required
            or overlap
            or (ot and ot.status == "approved" and not payable(row, ot))
            or (ot and ot.status == "pending")
        ):
            raise ConflictError("Selesaikan pemeriksaan kehadiran dan lembur terlebih dahulu.")
        approved = ot.approved_minutes if ot and ot.status == "approved" else 0
        entries.append(
            (row.actual_work_minutes, row.overtime_minutes, approved, entry_policy(c, row))
        )
        lines.append(
            [
                str(row.attendance_date),
                name,
                row.actual_check_in.astimezone(zone).strftime("%H:%M"),
                row.actual_check_out.astimezone(zone).strftime("%d/%m %H:%M"),
                row.actual_work_minutes,
                row.applied_break_minutes or 0,
                approved,
                "Ya" if (row.driver_activities or {}).get("travel") else "Tidak",
                "Terlambat" if row.late_minutes else "Hadir",
                "Ya" if bko else "Tidak",
                schedule_label(row.scheduled_check_in, row.scheduled_check_out, zone),
                "Ya" if corrected or row.attendance_status == "corrected" else "Tidak",
            ]
        )
    scheduled, missing, pending = await scheduled_days(db, c, start, end, worked, verified, zone)
    lines.extend(missing)
    lines.sort(key=lambda r: (r[0], r[1], r[2]))
    if not lines:
        raise ConflictError("Tidak ada kehadiran untuk periode ini.")
    return dict(
        start=str(start),
        end=str(end),
        rows=lines,
        estimate=service_estimate(entries),
        scheduled=scheduled,
        present=len(worked),
        unresolved=len(pending),
        **({"pending_days": pending} if pending else {}),
        **({"verified_days": list(verified)} if verified else {}),
        work=sum(r[4] for r in lines),
        overtime=sum(r[6] for r in lines),
    )


@router.get("")
async def list_files(ctx=context, db=database, client_id: UUID | None = None):
    org, today, role, sites = await access(db, ctx)
    if client_id:
        sites = {key: site for key, site in sites.items() if site[0].client_company_id == client_id}
    items = await db.scalars(
        select(File)
        .where(File.organization_id == org.id, File.contract_id.in_(sites))
        .order_by(File.created_at.desc())
    )
    return dict(
        role=role,
        today=today,
        contracts=[
            dict(id=k, name=name, cutoff=rule["cutoff"]) for k, (_, name, rule) in sites.items()
        ],
        enabled_kinds=[kind for kind, feature in FILE_FEATURES.items() if enabled(feature)],
        files=[
            public(i, role)
            for i in items
            if visible(i, role)
            and (
                role in ("hr", "supervisor")
                or i.kind == "timesheet"
                or not sites[i.contract_id][0].end_date
                or sites[i.contract_id][0].end_date >= today
            )
        ],
    )


@router.post("/timesheet", status_code=201)
async def draft(payload: Draft, request: Request, ctx=context, db=database):
    require("client_documents")
    org, today, role, sites = await access(db, ctx)
    if role != "hr" or payload.contract not in sites:
        raise ForbiddenError("Pembuatan rekap memerlukan HR.")
    c, _, _ = sites[payload.contract]
    await db.refresh(c, with_for_update=True)
    rule = effective(c, payload.end)
    if (
        not rule
        or payload.end >= today
        or payload.end < c.start_date
        or c.end_date
        and payload.end > c.end_date
    ):
        raise ValidationError("Pilih periode kontrak yang telah selesai.")
    await lock_draft(db, c.id, wait=True)
    start = period(c, payload.end)
    start = await uncovered_start(db, c, start, payload.end)
    if await db.scalar(
        select(File.id)
        .where(
            File.organization_id == org.id,
            File.contract_id == c.id,
            File.kind == "timesheet",
            File.data["start"].as_string() <= str(payload.end),
            File.data["end"].as_string() >= str(start),
        )
        .limit(1)
    ):
        raise ConflictError("Periode sudah tercakup. Gunakan revisi.")
    data = await snapshot(db, c, start, payload.end)
    item = File(
        organization_id=org.id,
        contract_id=c.id,
        kind="timesheet",
        state="draft",
        data=data,
        history=[],
    )
    return await save(db, ctx, request, item, "draft")


@router.post("/bko",status_code=201)
async def propose_bko(payload:BkoAssignmentCreate,request:Request,ctx=context,db=database):
    require("roster")
    from app.roster.service import create_bko
    _,_,role,sites=await access(db,ctx)
    if role not in ("hr","supervisor"):
        raise ForbiddenError("Hanya petugas organisasi dapat mengusulkan BKO.")
    item=await create_bko(db,ctx,payload,request,propose=True)
    if item.contract_id not in sites:
        raise ForbiddenError("Kontrak di luar cakupan.")
    return await save(db,ctx,request,item,"propose")


@router.post("/requests", status_code=201)
async def create_case(payload: Case, request: Request, ctx=context, db=database):
    require(FILE_FEATURES[payload.kind])
    org, today, role, sites = await access(db, ctx)
    if role not in ("main", "operations") or payload.contract not in sites:
        raise ForbiddenError("Akses PIC diperlukan.")
    c, _, _ = sites[payload.contract]
    team = await site_team(db, org.id, [c.office_id], today)
    person = next(
        (p for p in team if p["contract"] == str(c.id) and p["id"] == payload.employee), None
    )
    if not person:
        raise ForbiddenError("Driver di luar kontrak.")
    if payload.kind == "rating":
        if len(payload.scores or []) != 6 or any(not 1 <= score <= 5 for score in payload.scores):
            raise ValidationError("Isi enam nilai dari 1 sampai 5.")
    elif payload.scores is not None:
        raise ValidationError("Nilai hanya untuk evaluasi.")
    data = dict(
        name=person["name"],
        employee=str(payload.employee),
        note=payload.note,
        urgent=payload.urgent,
        scores=payload.scores,
        date=str(today),
    )
    item = File(
        organization_id=org.id,
        contract_id=c.id,
        kind=payload.kind,
        state="open",
        data=data,
        history=[],
    )
    return await save(db, ctx, request, item, "open")


async def require_file(db, org, sites, key, role, lock=False):
    stmt = select(File).where(
        File.id == key, File.organization_id == org.id, File.contract_id.in_(sites)
    )
    item = await db.scalar(stmt.with_for_update() if lock else stmt)
    if not item or not visible(item, role):
        raise ForbiddenError("Dokumen di luar cakupan.")
    return item


@router.post("/{key}/decision")
async def decide(key: UUID, payload: Decision, request: Request, ctx=context, db=database):
    org, _, role, sites = await access(db, ctx)
    item = await require_file(db, org, sites, key, role, True)
    if len(item.history) != payload.version:
        raise ConflictError("Versi berubah. Muat ulang.")
    if payload.action not in actions(item, role):
        raise ForbiddenError("Tindakan tidak diizinkan.")
    if payload.action in ("return", "review", "close", "correct", "absence") and len(payload.note) < 3:
        raise ValidationError("Berikan alasan atau hasil pemeriksaan.")
    if item.kind=="bko":
        from app.roster.service import create_bko
        c = sites[item.contract_id][0]
        if c.end_date and c.end_date < utcnow().astimezone(ZoneInfo(org.timezone)).date():
            raise ForbiddenError("Kontrak berakhir.")
        if payload.action=="assign":
            await create_bko(db,ctx,BkoAssignmentCreate.model_validate(item.data["proposal"]),request,approval=item)
        if payload.action=="cancel" and not payload.note:
            raise ValidationError("Alasan pembatalan wajib diisi.")
        item.state={"assign":"assigned","accept":"approved","return":"returned","cancel":"cancelled"}[payload.action]
        return await save(db,ctx,request,item,payload.action,payload.note)
    previous = None
    if payload.action in ("validate", "confirm", "close") and item.history[-1]["user"] == str(
        ctx.user.id
    ):
        raise ForbiddenError("Pemeriksa dan pemberi keputusan harus berbeda.")
    if item.kind == "timesheet" and payload.action != "return":
        data = item.data
        c = sites[item.contract_id][0]
        start, end = date.fromisoformat(data["start"]), date.fromisoformat(data["end"])
        verified = data.get("verified_days", [])
        current = await snapshot(db, c, start, end, verified)
        if payload.action == "correct":
            if await db.scalar(select(File.id).where(
                File.organization_id == org.id, File.contract_id == c.id,
                File.data["replaces"].as_string() == str(item.id))):
                raise ConflictError("Koreksi sudah dibuat.")
            if current == {k:v for k,v in data.items() if k != "replaces"}:
                raise ConflictError("Belum ada perubahan data sumber.")
            revision = File(organization_id=org.id, contract_id=c.id, kind="timesheet",
                            state="draft", data=dict(current, replaces=str(item.id)), history=[])
            return await save(db, ctx, request, revision, "correct", payload.note)
        if "replaces" in data:
            current["replaces"] = data["replaces"]
        if payload.action == "absence":
            if not payload.sync_checked or payload.missing_key not in current.get("pending_days", {}):
                raise ValidationError("Periksa sinkronisasi dan pilih hari yang belum terverifikasi.")
            if current != data:
                raise ConflictError("Data telah berubah. Kembalikan untuk revisi.")
            item.data = await snapshot(db, c, start, end, [*verified, payload.missing_key])
            if "replaces" in data:
                item.data = dict(item.data, replaces=data["replaces"])
            return await save(db, ctx, request, item, "absence", payload.note, data)
        if payload.action == "confirm" and data.get("replaces"):
            prior = await require_file(db, org, sites, UUID(data["replaces"]), role, True)
            if prior.state != "locked" or prior.contract_id != c.id:
                raise ConflictError("Versi sebelumnya sudah diganti.")
            prior.state = "superseded"
            prior.history = [*prior.history, dict(action="superseded", user=str(ctx.user.id),
                at=utcnow().isoformat(), note="", replacement=str(item.id))]
            await log_audit(
                db, ctx, action="driver.file_superseded", resource_type="driver_file",
                resource_id=prior.id, organization_id=org.id, request=request,
                before={"version": len(prior.history) - 1, "state": "locked"},
                after={"state": prior.state, "replacement": str(item.id)},
            )
        if current["unresolved"] and payload.action != "revise":
            raise ConflictError("Periksa hari tanpa kehadiran sebelum melanjutkan.")
        if payload.action == "revise":
            previous = data
            item.data = current
        elif current != data:
            raise ConflictError("Kehadiran berubah. Kembalikan untuk revisi.")
    item.state = dict(
        verify="hr",
        validate="pic",
        confirm="locked",
        revise="draft",
        review="reviewed",
        close="closed",
    ).get(payload.action, "returned")
    return await save(db, ctx, request, item, payload.action, payload.note, previous)


@router.get("/{key}/export")
async def export(key: UUID, request: Request, fmt: Literal["xlsx", "pdf"], ctx=context, db=database):
    org, _, role, sites = await access(db, ctx)
    item = await require_file(db, org, sites, key, role)
    if item.kind != "timesheet" or item.state not in ("locked", "superseded"):
        raise ConflictError("Timesheet belum dikonfirmasi.")
    await require_export_verification(db, ctx, request)
    data = item.data
    report = dict(
        title=("ARSIP DIGANTI · " if item.state == "superseded" else "") + f"Timesheet Driver {item.id}",
        rows=data["rows"],
        columns=[
            "Tanggal",
            "Driver",
            "Masuk",
            "Pulang",
            "Kerja (mnt)",
            "Jeda (mnt)",
            "Lembur (mnt)",
            "Dinas",
            "Status",
            "BKO",
            *(["Jadwal", "Koreksi"] if len(data["rows"][0]) > 10 else []),
        ],
        totals={
            "Jadwal": data["scheduled"],
            "Hadir": data["present"],
            "Kerja": data["work"],
            "Lembur": data["overtime"],
        },
    )
    response = await run_in_threadpool(
        download, "timesheet", fmt, data["start"] + " – " + data["end"], report
    )
    await log_audit(db, ctx, action="driver.file_export", resource_type="driver_file",
        resource_id=item.id, organization_id=org.id, request=request,
        after=dict(format=fmt, version=len(item.history), state=item.state))
    await db.commit()
    return response
