"""Read-only triage of observed attendance conditions by site and duty date."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import load_only

from app.attendance.repositories import (
    add_exception,
    get_open_record,
    record_service_filter,
    resolve_duty,
)
from app.attendance.services.attendance_engine import checkout_deadline
from app.biometrics.services._common import hash_secret
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, ValidationError
from app.core.timezones import local_date
from app.models.entities import AttendanceCorrectionRequest as Correction
from app.models.entities import AttendanceException as Case
from app.models.entities import AttendanceRecord as Record
from app.models.entities import AttendanceSession, Employee, Office
from app.permissions.context import (
    AUDITOR,
    BUJP_ADMIN,
    HR_ADMIN,
    KORLAP,
    OFFICE_ADMIN,
    SQUAD_LEADER,
    SUPER_ADMIN,
    SUPERVISOR,
    TenantContext,
)
from app.permissions.dependencies import get_tenant_context
from app.phase6.services import report_employee_ids
from app.phase6.summary_roster import overdue, roster_coverage
from app.schemas.common import ServiceLine

router = APIRouter(prefix="/attendance", tags=["Attendance"])
READ_ROLES = {
    SUPER_ADMIN,
    HR_ADMIN,
    OFFICE_ADMIN,
    SUPERVISOR,
    AUDITOR,
    SQUAD_LEADER,
    BUJP_ADMIN,
    KORLAP,
}


class Pattern(BaseModel):
    office_id: UUID
    office_name: str
    category: str
    label: str
    risk: Literal["high", "medium", "low", "administrative"]
    urgency: Literal["technical", "priority", "routine"]
    reason: str
    occurrences: int
    affected_people: int
    repeated_people: int
    site_pattern: bool


class Patterns(BaseModel):
    person_threshold: int
    site_threshold: int
    items: list[Pattern]


RULES = {
    "overlap": (
        "Penugasan tumpang tindih",
        "medium",
        "Dua penugasan personel berlangsung bersamaan. Periksa jadwal dan lokasi.",
    ),
    "gps": ("Gangguan GPS", "medium", "Akurasi GPS rendah atau lokasi tidak tersedia."),
    "radius": (
        "Di luar radius",
        "medium",
        "Posisi di luar batas lokasi yang berlaku saat bertugas.",
    ),
    "identity": (
        "Verifikasi gagal",
        "high",
        "Periksa kegagalan verifikasi wajah atau keaktifan secara individual.",
    ),
    "evidence": (
        "Konflik bukti",
        "high",
        "Periksa bukti tidak valid atau indikasi manipulasi secara individual.",
    ),
    "schedule": ("Tanpa jadwal", "medium", "Tidak ditemukan penugasan yang sesuai."),
    "late": ("Terlambat", "low", "Masuk melewati toleransi penugasan."),
    "early": ("Pulang awal", "low", "Waktu pulang mendahului akhir shift."),
    "missing_in": (
        "Belum masuk",
        "low",
        "Belum ada catatan masuk setelah toleransi. Periksa status penugasan.",
    ),
    "missing_out": ("Belum pulang", "low", "Batas pulang terlewati tanpa catatan pulang."),
    "correction": (
        "Koreksi",
        "administrative",
        "Ada permintaan koreksi atau ketidaksesuaian jadwal.",
    ),
    "offline": (
        "Kehadiran luring",
        "medium",
        "Verifikasi hasil sinkronisasi dan waktu pengambilan bukti.",
    ),
    "duration": ("Durasi kerja", "medium", "Durasi kerja kurang dari target penugasan."),
}
CATEGORIES = {
    "poor_gps_accuracy": "gps",
    "gps_accuracy_exceeded": "gps",
    "geofence_unavailable": "gps",
    "outside_geofence": "radius",
    "outside_geofence_rejected": "radius",
    "failed_face_verification": "identity",
    "failed_liveness": "identity",
    "invalid_gps_evidence": "evidence",
    "mock_location": "evidence",
    "identity_conflict": "evidence",
    "evidence_conflict": "evidence",
    "suspected_manipulation": "evidence",
    "device_clock_inconsistency": "evidence",
    "no_schedule_assignment": "schedule",
    "unassigned_shift": "schedule",
    "late_arrival": "late",
    "early_departure": "early",
    "schedule_mismatch": "correction",
    "outside_attendance_window": "correction",
}


def _now():
    return datetime.now(UTC)


def _pattern(site, name, category, duties, person_threshold, site_threshold):
    people = Counter(person for person, _ in duties)
    repeated = sum(count >= person_threshold for count in people.values())
    shared = len(people) >= site_threshold
    label, risk, reason = RULES[category]
    urgency = "routine"
    if category == "gps" and shared:
        urgency = "technical"
        reason += (
            " Periksa perangkat, jaringan dan konfigurasi lokasi. Jangan terapkan sanksi otomatis."
        )
    elif risk == "high" or category == "missing_in" or shared or repeated:
        urgency = "priority"
    return Pattern(
        office_id=site,
        office_name=name,
        category=category,
        label=label,
        risk=risk,
        urgency=urgency,
        reason=reason,
        occurrences=len(duties),
        affected_people=len(people),
        repeated_people=repeated,
        site_pattern=shared,
    )


async def _record_groups(db, org, employees, sites, start, end, service_line, now, groups):
    correction = (
        select(Correction.id)
        .where(
            Correction.organization_id == Record.organization_id,
            Correction.employee_id == Record.employee_id,
            Correction.attendance_record_id == Record.id,
        )
        .exists()
    )
    stmt = (
        select(Record, Case.code, correction)
        .outerjoin(
            Case,
            and_(
                Case.attendance_record_id == Record.id,
                Case.organization_id == Record.organization_id,
                Case.employee_id == Record.employee_id,
                Case.status != "dismissed",
            ),
        )
        .where(
            Record.organization_id == org,
            Record.employee_id.in_(employees),
            Record.office_id.in_(sites),
            Record.attendance_date.between(start, end),
            Record.attendance_status != "cancelled",
            record_service_filter(service_line),
        )
        .options(
            load_only(
                Record.office_id,
                Record.employee_id,
                Record.roster_assignment_id,
                Record.attendance_date,
                Record.policy_snapshot,
                Record.actual_check_in,
                Record.actual_check_out,
                Record.scheduled_check_out,
                Record.check_out_status,
                Record.attendance_status,
                Record.status,
                Record.late_minutes,
                Record.early_departure_minutes,
                Record.source,
                Record.actual_work_minutes,
                Record.target_work_minutes,
            )
        )
    )
    for record, code, corrected in await db.execute(stmt):
        key = (record.employee_id, str(record.roster_assignment_id or record.id))
        categories = set()
        if code in CATEGORIES:
            categories.add(CATEGORIES[code])
        if record.late_minutes > 0:
            categories.add("late")
        if record.early_departure_minutes > 0:
            categories.add("early")
        if corrected:
            categories.add("correction")
        if record.source == "offline":
            categories.add("offline")
        if (
            record.actual_check_in
            and record.attendance_status != "rejected"
            and record.status != "rejected"
            and not record.actual_check_out
            and record.check_out_status != "pending_review"
            and now > checkout_deadline(record)
        ):
            categories.add("missing_out")
        if (
            record.actual_check_out
            and record.target_work_minutes
            and record.actual_work_minutes < record.target_work_minutes
        ):
            categories.add("duration")
        for category in categories:
            groups[record.office_id, category].add(key)


@router.get("/exception-patterns", response_model=Patterns)
async def exception_patterns(
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
    date_from: date,
    date_to: date,
    office_id: UUID | None = None,
    service_line: ServiceLine | None = None,
    person_threshold: int = Query(3, ge=2, le=100),
    site_threshold: int = Query(3, ge=2, le=100),
):
    if not ctx.roles.intersection(READ_ROLES) or ctx.is_client_viewer:
        raise ForbiddenError("Akses pemeriksaan kehadiran tidak diizinkan.")
    if not 0 <= (date_to - date_from).days < 31:
        raise ValidationError("Pilih rentang satu sampai 31 tanggal bertugas.")
    org = ctx.organization_id
    stmt = select(Office.id, Office.name).where(
        Office.organization_id == org, Office.deleted_at.is_(None)
    )
    if not ctx.organization_wide_reports:
        stmt = stmt.where(Office.id.in_(ctx.report_office_ids))
    if office_id:
        stmt = stmt.where(Office.id == office_id)
    sites = dict((await db.execute(stmt)).all())
    if office_id and not sites:
        raise ForbiddenError("Lokasi di luar lingkup pemeriksaan.")
    employees = report_employee_ids(ctx).where(Employee.organization_id == org)
    now = _now()
    groups = defaultdict(set)
    await _record_groups(
        db, org, employees, sites.keys(), date_from, date_to, service_line, now, groups
    )
    await _observations(db, org, employees, sites, date_from, date_to, service_line, groups)
    details = []
    _, _, _, running = await roster_coverage(
        db,
        employees,
        set(sites),
        date_from,
        date_to,
        now,
        service_line,
        detail_rows=details,
    )
    _overlaps(details, groups)
    for person, site, day, starts, ends, shift, state, _ in details:
        if state == "absent" or (state == "not_checked_in" and now >= ends):
            groups[site, "missing_in"].add((person, (day, starts)))
    for row in running:
        if overdue(row, now):
            groups[row["office_id"], "missing_in"].add(
                (row["employee_id"], (row["duty_date"], row["starts_at"]))
            )
    items = [
        _pattern(site, sites[site], category, duties, person_threshold, site_threshold)
        for (site, category), duties in groups.items()
    ]
    order = {"technical": 0, "priority": 1, "routine": 2}
    items.sort(
        key=lambda item: (
            order[item.urgency],
            -item.occurrences,
            item.office_name,
            item.office_id,
            item.category,
        )
    )
    return Patterns(person_threshold=person_threshold, site_threshold=site_threshold, items=items)


def _overlaps(details, groups):
    # One sweep per employee. Adjacent intervals never overlap.
    latest = {}
    scheduled = [row for row in details if row[3] and row[4]]
    for index, row in enumerate(sorted(scheduled, key=lambda r: r[3])):
        person, site, _, starts, ends = row[:5]
        prior = latest.get(person)
        if prior and starts < prior[0]:
            groups[prior[1], "overlap"].add((person, prior[2]))
            groups[site, "overlap"].add((person, index))
        if not prior or ends > prior[0]:
            latest[person] = (ends, site, index)


RETRIES = {"gps_retry": "gps", "mock_location_signal": "evidence"}


async def observe_retry(db, ctx, payload, event_type):
    """Capture verified duty context, then roll back before recording the technical signal."""
    org, person = ctx.organization_id, ctx.employee_id
    session = await db.scalar(
        select(AttendanceSession).where(
            AttendanceSession.id == payload.session_id,
            AttendanceSession.organization_id == org,
            AttendanceSession.employee_id == person,
            AttendanceSession.event_type == event_type,
            AttendanceSession.session_token_hash == hash_secret(payload.session_token),
            AttendanceSession.status == "consumed",
        )
    )
    if not session or not session.consumed_at:
        return
    site, attempted_at = session.office_id, session.consumed_at
    zone = await db.scalar(
        select(Office.timezone).where(Office.id == site, Office.organization_id == org)
    )
    if not zone:
        return
    day = local_date(attempted_at, zone)
    duty_id = None
    duty_line = None
    if event_type == "check_in":
        duty = await resolve_duty(db, org, person, site, attempted_at)
        if duty:
            day, duty_line, duty_id = duty.duty_date, duty.service_line, str(duty.id)
    else:
        record = await get_open_record(db, org, person, on_date=day)
        if not record or record.office_id != site:
            return
        day = record.attendance_date or day
        duty_line = record.service_line_at_entry
        duty_id = str(record.roster_assignment_id) if record.roster_assignment_id else None
    day = day.isoformat()
    await db.rollback()
    # Serialize separate retry sessions for one person without consuming either session.
    current_line = await db.scalar(
        select(Employee.service_line)
        .where(Employee.id == person, Employee.organization_id == org)
        .with_for_update()
    )
    if not current_line:
        return
    line = duty_line or current_line
    code = "mock_location_signal" if payload.is_mock_location is True else "gps_retry"
    details = {"office_id": str(site), "workday": day, "service_line": line, "duty": duty_id or day}
    existing = await db.scalar(
        select(Case.id)
        .where(
            Case.organization_id == org,
            Case.employee_id == person,
            Case.code == code,
            Case.details["office_id"].as_string() == str(site),
            Case.details["duty"].as_string() == details["duty"],
        )
        .limit(1)
    )
    if not existing:
        observation = await add_exception(
            db, organization_id=org, employee_id=person, code=code, details=details
        )
        if code == "gps_retry":
            # The retry was returned to the device. It is not an outstanding approval.
            observation.status = "resolved"
            observation.resolved_at = attempted_at
    await db.commit()


async def _observations(db, org, employees, sites, start, end, service_line, groups):
    lookup = {str(key): key for key in sites}
    stmt = select(Case.employee_id, Case.code, Case.details).where(
        Case.organization_id == org,
        Case.employee_id.in_(employees),
        Case.code.in_(RETRIES.keys()),
        Case.status != "dismissed",
        Case.details["office_id"].as_string().in_(lookup.keys()),
        Case.details["workday"].as_string().between(start.isoformat(), end.isoformat()),
    )
    if service_line:
        stmt = stmt.where(Case.details["service_line"].as_string() == service_line)
    for person, code, details in await db.execute(stmt):
        groups[lookup[details["office_id"]], RETRIES[code]].add((person, details["duty"]))
