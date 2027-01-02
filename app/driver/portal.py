"""Explicitly scoped client actions, independent of the read-only overview."""

from collections import defaultdict
from datetime import timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert

from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.placements import contracts
from app.driver.policy import require_enabled
from app.driver.report_access import active_contracts, local_context
from app.driver.scope import for_organization, reviewers
from app.driver.trips import context, database
from app.phase6.overtime_evidence import stale
from app.models.entities import (
    AttendanceBreak,
    DriverLicense,
    DriverPlacement,
    EmployeeDailyShift,
    RosterAssignment,
    DriverTrip,
    DriverVehicle,
    Employee,
    EmployeeOffice,
    PolicyNotice,
    Role,
    User,
    UserRole,
)
from app.models.entities import AttendanceRecord as Record
from app.models.entities import ClientCompanyUser as Member
from app.models.entities import ClientServiceContract as Contract
from app.models.entities import ReportOvertimeRequest as OT
from app.phase6.periods import require_open
from app.services.audit_service import log_audit

router = APIRouter()


async def client_scope(db, ctx, *, settlement=False):
    ctx = local_context(ctx)
    if not ctx.is_client_viewer or ctx.is_auditor:
        raise ForbiddenError("Akses akun klien diperlukan.")
    org = await require_enabled(db, ctx.organization_id)
    member = await db.scalar(
        select(Member).where(Member.organization_id == org.id, Member.user_id == ctx.user.id)
    )
    today = utcnow().astimezone(ZoneInfo(org.timezone)).date()
    allowed = set(
        await db.scalars(active_contracts(ctx, org, today).where(Contract.service_line == "driver"))
    )
    if settlement and org.driver_outsourcing:
        from app.driver.report_access import settlement_contracts
        allowed.update(await settlement_contracts(db, ctx, org, today))
    if not member or not allowed:
        raise ForbiddenError("Kontrak Driver tidak tersedia.")
    if org.driver_outsourcing and member.driver_delegation and (
            member.driver_delegation["start"] <= str(today) <= member.driver_delegation["end"]):
        from types import SimpleNamespace
        member = SimpleNamespace(driver_role="main", client_company_id=member.client_company_id)
    return member, allowed


async def main_users(db, org_id, client_id, office_id):
    from app.core.release_features import portal_company_enabled

    if not portal_company_enabled(UUID(str(client_id))):
        return set()
    from app.models.entities import Organization
    org = await db.get(Organization, org_id)
    day = str(utcnow().astimezone(ZoneInfo(org.timezone)).date())
    return set(
        await db.scalars(
            select(Member.user_id)
            .join(User, User.id == Member.user_id)
            .join(UserRole, UserRole.user_id == User.id)
            .join(Role, Role.id == UserRole.role_id)
            .where(
                Member.organization_id == org_id,
                Member.client_company_id == UUID(client_id),
                or_(Member.driver_role == "main", (Member.driver_delegation["start"].as_string() <= day)
                    & (Member.driver_delegation["end"].as_string() >= day)) if org.driver_outsourcing else Member.driver_role == "main",
                User.organization_id == org_id,
                User.is_active,
                UserRole.organization_id == org_id,
                Role.name == "client_viewer",
                or_(UserRole.office_id.is_(None), UserRole.office_id == office_id),
            )
        )
    )


async def _viewer_details(db, org, day, now, locations, people, records):
    from app.driver.outsourcing import durations, effective, eligible
    from app.driver.reports import work_minutes
    from app.driver.schedule import published, shift_bounds

    employees = {p.employee_id for p, _, _ in people}
    sites = {value[0] for value in locations.values()}
    licenses = {row.employee_id: row for row in await db.scalars(
        select(DriverLicense).where(DriverLicense.organization_id == org.id,
                                    DriverLicense.employee_id.in_(employees))
    )}
    schedules = defaultdict(list)
    for duty in await db.scalars(select(RosterAssignment).where(
        RosterAssignment.organization_id == org.id, RosterAssignment.office_id.in_(sites),
        RosterAssignment.employee_id.in_(employees), RosterAssignment.service_line == "driver",
        RosterAssignment.duty_date == day,
        RosterAssignment.status.in_(("assigned", "checked_in", "checked_out", "completed", "missed")),
    ).order_by(RosterAssignment.planned_start)):
        schedules[duty.employee_id, duty.office_id].append(
            dict(start=duty.planned_start, end=duty.planned_end))
    from app.models.entities import Shift
    for cell, shift, zone in await db.execute(published(org.id, day, day).where(
        EmployeeDailyShift.employee_id.in_(employees), Shift.office_id.in_(sites)
    )):
        start, end = shift_bounds(day, shift, zone)
        schedules.setdefault((cell.employee_id, shift.office_id), [dict(start=start, end=end)])

    pauses = defaultdict(list)
    for pause in await db.scalars(select(AttendanceBreak).where(
        AttendanceBreak.organization_id == org.id,
        AttendanceBreak.attendance_record_id.in_([r.id for r in records]),
        AttendanceBreak.status.in_(("open", "closed")),
    )):
        pauses[pause.attendance_record_id].append(pause)
    totals = defaultdict(lambda: dict(work_minutes=0, duty_minutes=0, standby_minutes=0))
    for record in records:
        if not record.actual_check_in:
            continue
        key = (record.employee_id, record.office_id, record.policy_snapshot["driver_contract"])
        work = work_minutes(record, pauses[record.id], now)
        totals[key]["work_minutes"] += work
        for field, minutes in durations(record, now, work).items():
            totals[key][field] += minutes

    details = {}
    for placement, _, site in people:
        employee = placement.employee_id
        for key in placement.contract_ids:
            location = locations.get(UUID(key))
            if location and location[0] == site:
                details[employee, site, key] = dict(
                    schedule=schedules[employee, site],
                    eligible_to_drive=eligible(licenses.get(employee), effective(location[2], day), day),
                    **totals[employee, site, key],
                )
    return details


@router.get("/portal")
async def overview(ctx=context, db=database):
    member, allowed = await client_scope(db, ctx, settlement=True)
    org = await require_enabled(db, ctx.organization_id)
    now = utcnow()
    day = now.astimezone(ZoneInfo(org.timezone)).date()
    active = set(await db.scalars(active_contracts(local_context(ctx), org, day).where(Contract.service_line == "driver")))
    locations = {
        c.id: (c.office_id, site, c)
        for c, _, site in await db.execute(contracts(org.id).where(Contract.id.in_(active)))
    }
    people = await db.execute(
        select(DriverPlacement, Employee.full_name, EmployeeOffice.office_id)
        .join(Employee, Employee.id == DriverPlacement.employee_id)
        .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
        .where(
            DriverPlacement.organization_id == org.id,
            Employee.organization_id == org.id,
            EmployeeOffice.organization_id == org.id,
            DriverPlacement.client_id == member.client_company_id,
            DriverPlacement.applied_at.is_not(None),
            DriverPlacement.start_date <= day,
            or_(DriverPlacement.end_date.is_(None), DriverPlacement.end_date >= day),
            Employee.service_line == "driver",
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
    )
    people = list(people)
    records = await db.scalars(
        select(Record).where(
            Record.organization_id == org.id,
            Record.service_line_at_entry == "driver",
            Record.check_in_status == "accepted",
            Record.policy_snapshot["driver_contract"].as_string().in_([str(c) for c in allowed]),
            or_(Record.attendance_date == day, Record.actual_check_out.is_(None)),
        )
    )
    records = list(records)
    details = await _viewer_details(db, org, day, now, locations, people, records) if org.driver_outsourcing else {}
    from app.driver.outsourcing import running
    states = {
        (r.employee_id, r.office_id, r.policy_snapshot["driver_contract"]): "Sudah pulang" if r.actual_check_out else "Bertugas" if running(r) else "Standby"
        for r in records
    }
    for employee, office, key in await db.execute(
        select(Record.employee_id, Record.office_id, Record.policy_snapshot["driver_contract"].as_string())
        .join(AttendanceBreak, AttendanceBreak.attendance_record_id == Record.id)
        .where(
            Record.organization_id == org.id,
            AttendanceBreak.organization_id == org.id,
            Record.actual_check_out.is_(None),
            AttendanceBreak.status == "open",
            Record.policy_snapshot["driver_contract"].as_string().in_([str(c) for c in allowed]),
        )
    ):
        states[employee, office, key] = "Istirahat"
    trips = await db.execute(
        select(DriverTrip, Employee.full_name)
        .join(Employee, Employee.id == DriverTrip.employee_id)
        .join(Record, Record.id == DriverTrip.attendance_id)
        .where(
            DriverTrip.organization_id == org.id,
            Employee.organization_id == org.id,
            Record.organization_id == org.id,
            DriverTrip.contract_id.in_(allowed),
            or_(Record.attendance_date == day, DriverTrip.ended_at.is_(None)),
        )
        .order_by(DriverTrip.started_at.desc())
    )
    journeys = []
    for t, name in ([] if org.driver_outsourcing else trips):
        if not t.ended_at:
            states[t.employee_id, t.office_id, str(t.contract_id)] = (
                "Dalam perjalanan" if t.status == "driving" else "Menunggu"
            )
        journeys.append(
            dict(
                driver=name,
                status=t.status,
                plate=t.route.get("plate"),
                destination=t.route["destination"],
                purpose=t.route["purpose"],
            )
        )
    drivers = []
    for p, name, site in people:
        for key in p.contract_ids:
            location = locations.get(UUID(key))
            if location and location[0] == site:
                drivers.append(
                    dict(
                        employee_id=p.employee_id,
                        name=name,
                        office_id=site,
                        contract_id=key,
                        site=location[1],
                        reserve=p.reserve,
                        **details.get((p.employee_id, site, key), {}),
                        status=states.get((p.employee_id, site, key), "Belum absen"),
                    )
                )
    plates = await db.scalars(
        select(DriverVehicle.plate).where(
            DriverVehicle.organization_id == org.id,
            DriverVehicle.client_id == member.client_company_id,
            DriverVehicle.status == "active",
            or_(
                DriverVehicle.office_id.is_(None),
                DriverVehicle.office_id.in_([v[0] for v in locations.values()]),
            ),
        )
    )
    pending = []
    if member.driver_role == "main":
        items = await db.execute(
            select(OT, Record, Employee.full_name)
            .join(Record, Record.id == OT.record_id)
            .join(Employee, Employee.id == Record.employee_id)
            .where(
                Record.organization_id == org.id,
                Employee.organization_id == org.id,
                Record.service_line_at_entry == "driver",
                OT.status == "pending",
                OT.pic_review["state"].as_string() == "waiting",
                Record.policy_snapshot["driver_contract"]
                .as_string()
                .in_([str(c) for c in allowed]),
            )
        )
        pending = [
            dict(
                id=row.id,
                driver=name,
                date=row.attendance_date,
                minutes=item.requested_minutes,
                reason=item.pic_review["history"][-1].get("reason",""),
                version=len(item.pic_review["history"]),
            )
            for item, row, name in items if not stale(row, item.work_snapshot)
        ]
    return dict(
        role=member.driver_role,
        drivers=drivers,
        outsourcing=org.driver_outsourcing,
        vehicles=[] if org.driver_outsourcing else list(plates),
        overtime=pending,
        trips=journeys,
    )


class Decision(BaseModel):
    action: Literal["confirm", "reject"]
    reason: str = Field(default="", max_length=500)
    version: int


@router.post("/portal/overtime/{key}")
async def decide(key: UUID, payload: Decision, request: Request, ctx=context, db=database):
    member, allowed = await client_scope(db, ctx, settlement=True)
    row = await db.scalar(
        select(Record)
        .where(
            Record.organization_id == ctx.organization_id,
            Record.id == key,
            Record.service_line_at_entry == "driver",
        )
        .with_for_update()
    )
    if (
        member.driver_role != "main"
        or not row
        or row.employee_id == ctx.employee_id
        or (row.policy_snapshot or {}).get("driver_contract") not in {str(k) for k in allowed}
    ):
        raise ForbiddenError("Konfirmasi memerlukan PIC Utama pada penempatan terkait.")
    item = await db.get(OT, key)
    if (
        not item
        or item.status != "pending"
        or item.requested_by == ctx.user.id
        or stale(row, item.work_snapshot)
        or (item.pic_review or {}).get("state") != "waiting"
        or len(item.pic_review["history"]) != payload.version
    ):
        raise ConflictError("Pengajuan telah berubah.")
    await require_open(db, row.office_id, row.attendance_date, payroll_only=True)
    state = "confirmed" if payload.action == "confirm" else "returned"
    if state == "returned" and not payload.reason.strip():
        raise ValidationError("Alasan penolakan wajib diisi.")
    entry = dict(
        state=state, user=str(ctx.user.id), at=utcnow().isoformat(), reason=payload.reason.strip()
    )
    item.pic_review = dict(state=state, history=[*item.pic_review["history"], entry])
    if state == "returned":
        item.status = "rejected"
        users = {item.requested_by}
        message = "PIC mengembalikan lembur. Periksa alasan dan ajukan ulang."
    else:
        scope = await for_organization(db, ctx.organization_id)
        users = scope.recipients(row.office_id, row.employee_id, row.policy_snapshot.get("driver_contract"))[0]
        message = "Lembur telah dikonfirmasi PIC dan menunggu verifikasi."
    for user in users:
        db.add(
            PolicyNotice(
                organization_id=ctx.organization_id,
                user_id=user,
                email_pending=False,
                event=f"driver-pic:{key}:{payload.version}:{state}",
                message=message,
            )
        )
    await log_audit(
        db,
        ctx,
        action="driver.pic_" + state,
        resource_type="attendance_record",
        resource_id=key,
        after=entry,
        request=request,
    )
    await db.commit()
    return {"status": state}


async def remind(db, org, now):
    items = await db.execute(
        select(OT, Record)
        .join(Record, Record.id == OT.record_id)
        .where(
            Record.organization_id == org.id,
            OT.status == "pending",
            OT.requested_at <= now - timedelta(hours=24),
            OT.pic_review["state"].as_string() == "waiting",
        )
        .with_for_update(skip_locked=True)
    )
    for item, row in items:
        if stale(row, item.work_snapshot):
            continue
        hours = 48 if item.requested_at <= now - timedelta(hours=48) else 24
        if hours == 48:
            scope = await for_organization(db, org.id)
            users = scope.hr | scope.recipients(row.office_id, row.employee_id, row.policy_snapshot.get("driver_contract"))[0]
        else:
            users = await main_users(
                db, org.id, row.policy_snapshot["driver_client"], row.office_id
            )
        for user in users:
            await db.execute(
                insert(PolicyNotice)
                .values(
                    organization_id=org.id,
                    user_id=user,
                    event=f"driver-pic:{row.id}:{len(item.pic_review['history'])}:{hours}h",
                    message=f"Lembur Driver menunggu konfirmasi PIC selama {hours} jam.",
                    email_pending=False,
                    push_pending=True,
                )
                .on_conflict_do_nothing(constraint="uq_policy_notice")
            )


@router.post("/temporary/{key}/approve")
async def approve(key: UUID, request: Request, kind: str, ctx=context, db=database):
    scope = await reviewers(db, ctx)
    org = await require_enabled(db, ctx.organization_id)
    if org.driver_outsourcing:
        raise ForbiddenError("Kendaraan dikelola klien.")
    v = await db.scalar(
        select(DriverVehicle)
        .where(
            DriverVehicle.organization_id == org.id,
            DriverVehicle.id == key,
            DriverVehicle.status == "temporary",
        )
        .with_for_update()
    )
    if not v or not v.details.get("requested_for") or v.details.get("approved_for"):
        raise ConflictError("Permintaan tidak tersedia.")
    row = await db.get(Record, UUID(v.details["requested_for"]))
    if (
        not row
        or row.organization_id != org.id
        or row.actual_check_out
        or row.check_in_status != "accepted"
    ):
        raise ConflictError("Periode kerja tidak tersedia.")
    scope.require(row.office_id, row.employee_id)
    if kind not in (org.driver_settings or {}).get("accepted_classes", {}):
        raise ValidationError("Jenis kendaraan belum dikonfigurasi.")
    v.details = dict(v.details, kind=kind, approved_for=str(row.id), approved_by=str(ctx.user.id))
    v.version += 1
    await log_audit(
        db,
        ctx,
        action="driver.vehicle_approved",
        resource_type="driver_vehicle",
        resource_id=key,
        after={"attendance": str(row.id)},
        request=request,
    )
    await db.commit()
    return {"status": "approved"}
