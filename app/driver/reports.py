"""Driver operational reports. Client rows are aggregated before serialization."""
from collections import defaultdict
from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Request, Response
from app.services.web_factors import require_export_verification
from sqlalchemy import String, cast, and_, case, false, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.attendance.services.calculator import _sum_breaks
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, ValidationError
from app.driver.policy import require_enabled
from app.driver.report_access import access, active_contracts, local_context
from app.driver.report_exports import download
from app.driver.trips import summarize
from app.models.entities import (
    AttendanceBreak, AttendanceRecord as A, ClientCompany,
    ClientServiceContract as Contract, DriverCorrection, DriverLicense,
    DriverTransfer, DriverTrip as Trip, Employee, Office, ReportOvertimeRequest as OT,
)
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.report_modes import report_permissions
from app.phase6.services import report_employee_ids

router = APIRouter()
BASE = ["Tanggal", "Lokasi", "Driver"]
TRIP = BASE + ["Klien", "Kendaraan"]
REPORTS = {
    "attendance": ("Rekap absensi", BASE + ["Status", "Masuk", "Pulang", "Terlambat (mnt)", "Kerja (mnt)"], [6, 7]),
    "logbook": ("Logbook perjalanan", TRIP + ["Tujuan", "Keperluan", "Mulai", "Selesai", "Status"], []),
    "distance": ("Rekap kilometer", ["Driver", "Kendaraan", "Jarak (km)"], [2]),
    "vehicles": ("Penggunaan kendaraan", TRIP + ["Mulai", "Selesai", "Km awal", "Km akhir", "Status"], []),
    "overtime": ("Lembur", BASE + ["Diajukan", "Usulan (mnt)", "Diverifikasi", "Keputusan", "Status", "Disetujui (mnt)"], [4, 8]),
    "productivity": ("Produktivitas driver", BASE + ["Perjalanan", "Mengemudi (mnt)", "Menunggu (mnt)", "Standby (mnt)"], [3, 4, 5, 6]),
    "exceptions": ("Pengecualian", TRIP + ["Mulai", "Jenis", "Keterangan", "Keputusan"], []),
}
CLIENT = {
    "attendance": ("Kehadiran Driver", ["Tanggal", "Lokasi", "Hadir", "Sedang bertugas", "Tugas selesai"], [2, 3, 4]),
    "logbook": ("Ringkasan perjalanan", ["Tanggal", "Lokasi", "Perjalanan", "Berjalan", "Selesai", "Terhenti"], [2, 3, 4, 5]),
}
TRIP_REPORTS = {"logbook", "vehicles", "distance", "exceptions"}


def work_minutes(record, pauses, now):
    if record.actual_check_out:
        return record.actual_work_minutes
    elapsed = int((now - record.actual_check_in).total_seconds() // 60)
    rules = record.policy_snapshot or {}
    if rules.get("driver_break_mode", "manual") == "manual":
        minutes = _sum_breaks([(p.started_at, p.ended_at or now) for p in pauses], rules)
    else:
        minutes = (rules.get("work_window") or {}).get("break_minutes") or rules.get("driver_break_minutes", 0)
    return max(0, elapsed - minutes)


async def client_rows(db, ctx, org, kind, start, end, today, office_id, options):
    stmt = (select(A.attendance_date, Office.id, Office.name, Trip.employee_id, Trip.status)
            .select_from(Trip).join(A, A.id == Trip.attendance_id)
            .join(Contract, Contract.id == Trip.contract_id)
            .join(Office, Office.id == Contract.office_id)
            .where(A.organization_id == org.id, Trip.organization_id == org.id,
                   Contract.id.in_(active_contracts(ctx, org, today).correlate(None)),
                   Contract.service_line == "driver", A.attendance_status != "rejected",
                   Contract.start_date <= today, Contract.start_date <= A.attendance_date,
                   or_(Contract.end_date.is_(None), and_(Contract.end_date >= today, Contract.end_date >= A.attendance_date)),
                   Trip.office_id == Contract.office_id, Trip.employee_id == A.employee_id,
                   A.service_line_at_entry == "driver", A.check_in_status == "accepted",
                   A.attendance_date.between(start, end))
            .order_by(A.attendance_date, Office.name))
    groups = defaultdict(lambda: defaultdict(list))
    for day, key, name, person, status in await db.execute(stmt):
        options["office_id"][key] = name
        if not office_id or office_id == key:
            groups[day, key, name][person].append(status)
    if kind == "attendance":
        # Include paid standby even when no trip was logged. A shared office alone is insufficient.
        duties = await db.execute(select(A.attendance_date, Office.id, Office.name, A.employee_id, A.actual_check_out)
            .select_from(A).join(Office, Office.id == A.office_id)
            .join(Contract, cast(Contract.id, String) == A.policy_snapshot["driver_contract"].as_string())
            .where(A.organization_id == org.id, Office.organization_id == org.id, Contract.organization_id == org.id,
                   Contract.id.in_(active_contracts(ctx, org, today).correlate(None)), Contract.service_line == "driver",
                   Contract.office_id == A.office_id, A.service_line_at_entry == "driver", A.check_in_status == "accepted",
                   A.attendance_status != "rejected", A.attendance_date.between(start, end),
                   A.attendance_date >= Contract.start_date,
                   or_(Contract.end_date.is_(None), Contract.end_date >= A.attendance_date)))
        for day, key, name, person, closed in duties:
            options["office_id"][key] = name
            if not office_id or office_id == key:
                groups[day, key, name][person].append("completed" if closed else "standby")
    rows = []
    for (day, _, name), people in groups.items():
        if kind == "attendance":
            active = sum(any(s in ("driving", "waiting", "standby") for s in statuses) for statuses in people.values())
            counts = [len(people), active, len(people)-active]
        else:
            statuses = [s for values in people.values() for s in values]
            counts = [len(statuses), statuses.count("driving")+statuses.count("waiting"),
                      statuses.count("completed"), statuses.count("interrupted")]
        rows.append([day.isoformat(), name, *counts])
    return rows


async def internal_rows(db, ctx, org, kind, start, end, now, filters, options):
    legacy = case((DriverTransfer.applied_at > A.occurred_at, "manpower"), else_=Employee.service_line)
    site = Trip.office_id if kind in TRIP_REPORTS else A.office_id
    include_trips = not org.driver_outsourcing and (kind in TRIP_REPORTS or kind == "productivity")
    match_contract = (Contract.id == Trip.contract_id if kind in TRIP_REPORTS else
                      cast(Contract.id, String) == A.policy_snapshot["driver_contract"].as_string())
    from app.phase6.driver_overtime import payable
    from app.phase6.overtime_evidence import overlap_exists

    blocked = set()
    stmt = (select(A, Employee.full_name, DriverLicense.category, Office, Trip, Contract.client_company_id,
                   ClientCompany.name, OT, overlap_exists() if kind == "overtime" else false())
            .select_from(A).join(Employee, Employee.id == A.employee_id)
            .outerjoin(DriverLicense, and_(DriverLicense.employee_id == Employee.id, DriverLicense.organization_id == org.id))
            .outerjoin(DriverTransfer, and_(DriverTransfer.employee_id == Employee.id, DriverTransfer.organization_id == org.id))
            .outerjoin(Trip, and_(include_trips, Trip.attendance_id == A.id, Trip.organization_id == org.id, Trip.employee_id == A.employee_id))
            .join(Office, Office.id == site)
            .outerjoin(Contract, and_(match_contract, Contract.organization_id == org.id,
                                      Contract.office_id == site, Contract.service_line == "driver"))
            .outerjoin(ClientCompany, and_(ClientCompany.id == Contract.client_company_id, ClientCompany.organization_id == org.id))
            .outerjoin(OT, OT.record_id == A.id)
            .where(A.organization_id == org.id, Employee.organization_id == org.id, Office.organization_id == org.id,
                   A.employee_id.in_(report_employee_ids(ctx)), A.attendance_date.between(start, end),
                   A.actual_check_in.is_not(None), func.coalesce(A.service_line_at_entry, legacy) == "driver")
            .order_by(A.attendance_date, Employee.full_name, A.id, Trip.started_at, Trip.id))
    if not ctx.is_super_admin and not ctx.roles & {"hr_admin", "auditor"}:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if allowed or "supervisor" not in ctx.roles:
            stmt = stmt.where(site.in_(allowed))
            if kind == "productivity":
                # Never derive time from trips outside the caller's placement.
                outside = select(Trip.attendance_id).where(Trip.organization_id == org.id, Trip.office_id.not_in(allowed))
                stmt = stmt.where(A.id.not_in(outside))
    if kind == "overtime":
        stmt = stmt.where(OT.record_id.is_not(None))
    records = {}
    trips = defaultdict(list)
    rows = []
    distance = {}
    corrections = defaultdict(list)
    if kind == "exceptions":
        ids = stmt.with_only_columns(Trip.id).order_by(None)
        for item in await db.scalars(select(DriverCorrection).where(DriverCorrection.trip_id.in_(ids))
                                     .order_by(DriverCorrection.submitted_at)):
            corrections[item.trip_id].append(item)
    restricted = org.driver_outsourcing and "supervisor" in ctx.roles and not (ctx.is_super_admin or "hr_admin" in ctx.roles)
    if restricted:
        from app.driver.scope import reviewers
        scope = await reviewers(db, ctx)
    for record, name, category, office, trip, client_id, company, ot, overlap in await db.execute(stmt):
        if kind == "overtime" and overlap:
            blocked.add(record.id)
        if restricted and scope.contracts.get((record.policy_snapshot or {}).get("driver_contract")) != ctx.user.id:
            continue
        category = (record.policy_snapshot or {}).get("driver_category", category)
        fields = dict(employee_id=(record.employee_id, name), office_id=(office.id, office.name),
                      category=(category, category), client_id=(client_id, company))
        if kind in TRIP_REPORTS:
            fields.update(client_id=(client_id, company), vehicle_id=(trip.vehicle_id, trip.route["plate"]))
        for key, (value, label) in fields.items():
            if value:
                options[key][value] = label
        if any(value and fields[key][0] != value for key, value in filters.items()):
            continue
        base = [record.attendance_date.isoformat(), office.name, name]
        zone = ZoneInfo(office.timezone or org.timezone)
        if kind not in TRIP_REPORTS:
            records[record.id] = record, base, ot, zone
            if trip:
                trips[record.id].append(trip)
            continue
        route = trip.route | (trip.review or {}).get("effective", {})
        end_km = route.get("end_km", trip.end_km)
        decision = (trip.review or {}).get("exception", {}).get("action")
        status = "Ditolak" if decision == "reject" else trip.status
        base += [company or "-", route["plate"]]
        times = [stamp(trip.started_at, zone), stamp(trip.ended_at, zone)]
        if kind == "logbook":
            rows.append(base + [route["destination"], route["purpose"], *times, status])
        elif kind == "vehicles":
            rows.append(base + [*times, trip.start_km, end_km if end_km is not None else "-", status])
        elif kind == "distance":
            if end_km is not None and decision != "reject":
                group = distance.setdefault((record.employee_id, trip.vehicle_id), [name, route["plate"], 0])
                group[2] += end_km - trip.start_km
        else:
            flags = set(trip.flags)
            if not trip.ended_at and now.astimezone(zone).date() > trip.started_at.astimezone(zone).date():
                flags.add("overnight")
            if flags:
                rows.append(base + [times[0], "Bukti", ", ".join(sorted(flags)), decision or "pending"])
            for c in corrections[trip.id]:
                rows.append(base + [times[0], "Koreksi", c.reason, (c.decision or {}).get("action", "pending")])
    pauses = defaultdict(list)
    if records and kind != "overtime":
        for pause in await db.scalars(select(AttendanceBreak).where(
                AttendanceBreak.organization_id == org.id, AttendanceBreak.status.in_(("open", "closed")),
                AttendanceBreak.attendance_record_id.in_([key for key, (r, *_) in records.items() if not r.actual_check_out]))):
            pauses[pause.attendance_record_id].append(pause)
    for key, (record, base, ot, zone) in records.items():
        work = work_minutes(record, pauses[key], now)
        if kind == "attendance":
            rows.append(base + [record.attendance_status, stamp(record.actual_check_in, zone),
                                stamp(record.actual_check_out, zone), record.late_minutes, work])
        elif kind == "productivity":
            if org.driver_outsourcing:
                from app.driver.outsourcing import durations
                tracked = (record.policy_snapshot or {}).get("driver_activity")
                result = durations(record, now, work)
                rows.append(base + [work, result["duty_minutes"] if tracked else 0,
                                    result["standby_minutes"] if tracked else 0,
                                    "Ya" if (record.driver_activities or {}).get("travel") else "Tidak"])
                continue
            summary = summarize(trips[key], now, work)
            rows.append(base + [summary[k] for k in ("trip_count", "driving_minutes", "waiting_minutes", "standby_minutes")])
        else:
            rows.append(base + [stamp(ot.requested_at, zone), ot.requested_minutes, stamp(ot.verified_at, zone),
                                stamp(ot.decided_at, zone), ot.status, ot.approved_minutes if key not in blocked and payable(record, ot) else 0])
    return list(distance.values()) if kind == "distance" else rows


def stamp(value, zone):
    return value.astimezone(zone).strftime("%d/%m/%Y %H:%M") if value else "-"


@router.get("/reports/{kind}")
async def report(kind: str, start: date, end: date, response: Response, request: Request,
                 office_id: UUID | None = None, employee_id: UUID | None = None,
                 category: str | None = None, client_id: UUID | None = None, vehicle_id: UUID | None = None,
                 fmt: Literal["json", "xlsx", "pdf"] = "json",
                 ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    org = await require_enabled(db, ctx.organization_id)
    allowed, _ = await access(db, ctx, org)
    if not allowed:
        raise ForbiddenError("Laporan Driver di luar cakupan akses")
    ctx = local_context(ctx)
    permissions = report_permissions(ctx)
    client = ctx.is_client_viewer
    catalog = CLIENT if client else REPORTS
    if org.driver_outsourcing:
        catalog = {k:v for k,v in catalog.items() if k not in TRIP_REPORTS}
        if not client:
            catalog["productivity"] = ("Aktivitas Driver", BASE + ["Kerja (mnt)", "Bertugas (mnt)", "Standby (mnt)", "Luar kota"], [3, 4, 5])
    if kind not in catalog:
        raise ForbiddenError("Laporan tidak tersedia")
    if fmt != "json" and not permissions["reports.export"]:
        raise ForbiddenError("Tidak memiliki izin ekspor")
    if fmt != "json":
        await require_export_verification(db, ctx, request)
    if not 0 <= (end-start).days <= 365:
        raise ValidationError("Pilih periode 1 sampai 366 hari.")
    if (client and (employee_id or category or client_id)) or ((client or kind not in TRIP_REPORTS) and vehicle_id):
        raise ForbiddenError("Filter tidak tersedia")
    now = datetime.now(timezone.utc)
    options = defaultdict(dict)
    options["office_id"] = {}
    if client:
        today = now.astimezone(ZoneInfo(org.timezone)).date()
        rows = await client_rows(db, ctx, org, kind, start, end, today, office_id, options)
    else:
        filters = dict(office_id=office_id, employee_id=employee_id, category=category,
                       client_id=client_id, vehicle_id=vehicle_id)
        rows = await internal_rows(db, ctx, org, kind, start, end, now, filters, options)
    title, columns, numeric = catalog[kind]
    totals = {"Baris": len(rows), **{columns[i]: sum(row[i] for row in rows) for i in numeric}}
    result = dict(title=title, columns=columns, rows=rows, totals=totals)
    if fmt != "json":
        return await run_in_threadpool(download, kind, fmt, f"{start} - {end}", result)
    response.headers["Cache-Control"] = "private, no-store"
    return dict(result, options={k: {str(i): label for i, label in values.items()} for k, values in options.items()},
                reports={k: v[0] for k, v in catalog.items()}, can_export=permissions["reports.export"], client=client)
