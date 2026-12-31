from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import Request
from sqlalchemy import Select, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.selectable import Subquery

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceRecord,
    CleaningArea,
    CleaningAreaAssignment,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    LeaveAbsence,
    LeaveRequest,
    Office,
    Position,
    RosterAssignment,
    RosterPost,
    Shift,
    ShiftExceptionRequest,
    ShiftScheduleWeek,
)
from app.permissions.context import HR_ADMIN, OFFICE_ADMIN, SQUAD_LEADER, SUPERVISOR, TenantContext
from app.repositories import base, tenant
from app.repositories.employees import build_employee_query
from app.schedules.matrix_schemas import (
    MatrixCoverage,
    SchedulingPolicy,
    ShiftMatrixCellResponse,
    ShiftMatrixCellUpdate,
    ShiftMatrixGenerateRequest,
    ShiftMatrixGenerateResponse,
    ShiftMatrixKpi,
    ShiftMatrixPublishRequest,
    ShiftMatrixPublishResponse,
    ShiftMatrixResponse,
    ShiftMatrixRow,
    ShiftMatrixShift,
)
from app.schedules.services.duty_constraints import load_constraints
from app.services.audit_service import log_audit

INSERT_CHUNK_SIZE = 1000


def _require_monday(week_start: date) -> None:
    # Adjacent duties and their overnight ends must fit in the calendar.
    if not date.min + timedelta(days=7) <= week_start <= date.max - timedelta(days=14):
        raise ValidationError("Minggu di luar rentang kalender.")
    if week_start.weekday() != 0:
        raise ValidationError("week_start must be a Monday")


def _chunks(items: list[dict[str, Any]], size: int) -> Iterator[list[dict[str, Any]]]:
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _paid_minutes(shift: Shift) -> int:
    # Shifts ending at or before their start are treated as crossing midnight.
    start = shift.start_time.hour * 60 + shift.start_time.minute
    end = shift.end_time.hour * 60 + shift.end_time.minute
    if shift.crosses_midnight or end <= start:
        end += 24 * 60
    return max(0, end - start - shift.break_duration_minutes)


def _admin_scope(ctx: TenantContext) -> bool:
    return ctx.is_super_admin or bool(ctx.roles & {HR_ADMIN, OFFICE_ADMIN})


def can_decide_exceptions(ctx: TenantContext, office: Office) -> bool:
    return ctx.is_super_admin or any(
        grant.name == HR_ADMIN and grant.office_id in (None, office.id)
        and (grant.organization_id or ctx.organization_id) == office.organization_id
        for grant in ctx.grants
    )


async def scheduling_offices(db: AsyncSession, ctx: TenantContext) -> list[Office]:
    offices = (await db.scalars(select(Office).where(
        Office.deleted_at.is_(None), Office.organization_id.in_(ctx.organization_ids)
    ).order_by(Office.name))).all() if not ctx.is_super_admin else (await db.scalars(
        select(Office).where(Office.deleted_at.is_(None)).order_by(Office.name)
    )).all()
    allowed = []
    for office in offices:
        try:
            await _office_in_scope(db, ctx, office.id)
        except ForbiddenError:
            continue
        allowed.append(office)
    return allowed


async def _office_in_scope(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await tenant.get_office(db, office_id)
    if not office:
        raise NotFoundError("Office not found")
    ctx.assert_org_access(office.organization_id)
    admin_grant = any(
        grant.organization_id in (None, office.organization_id)
        and (grant.organization_id is not None or ctx.organization_id == office.organization_id)
        and ((grant.name == HR_ADMIN and grant.office_id in (None, office.id))
             or (grant.name == OFFICE_ADMIN and (
                 grant.office_id == office.id or (grant.office_id is None and office.id in ctx.employee_office_ids)
             )))
        for grant in ctx.grants
    )
    if ctx.is_super_admin or admin_grant:
        return office
    if not _admin_scope(ctx) and ctx.employee_id and office.id in ctx.employee_office_ids:
        employee = await db.get(Employee, ctx.employee_id)
        role = {"cleaning": SUPERVISOR, "security": SQUAD_LEADER}.get(employee.service_line) if employee else None
        if (employee and employee.status == "active" and employee.deleted_at is None
            and employee.organization_id == office.organization_id and any(
                grant.name == role
                and grant.organization_id in (None, office.organization_id)
                and grant.office_id in (None, office.id)
                for grant in ctx.grants
            )):
            return office
    raise ForbiddenError("Akses penjadwalan lokasi tidak tersedia")


async def _active_shifts(db: AsyncSession, office: Office) -> list[Shift]:
    result = await db.scalars(
        select(Shift)
        .where(Shift.organization_id == office.organization_id, Shift.office_id == office.id, Shift.status == "active")
        .order_by(Shift.start_time.asc(), Shift.name.asc())
    )
    return list(result.all())


def _primary_office():
    # Match the office used by mobile when resolving the published week.
    return (
        select(EmployeeOffice.office_id)
        .where(EmployeeOffice.employee_id == Employee.id)
        .order_by(EmployeeOffice.is_primary.desc(), EmployeeOffice.created_at, EmployeeOffice.office_id)
        .limit(1)
        .scalar_subquery()
    )


def _employee_scope(
    ctx: TenantContext, office: Office, search: str | None = None, service_line: str | None = None
) -> Select:
    query = build_employee_query(
        ctx, status="active", search=search, service_line=service_line
    ).where(Employee.organization_id == office.organization_id, _primary_office() == office.id)
    if _admin_scope(ctx):
        return query
    lead_service = select(Employee.service_line).where(Employee.id == ctx.employee_id).scalar_subquery()
    return query.where(Employee.manager_id == ctx.employee_id, Employee.service_line == lead_service)


def _week_query(office: Office, week_start: date) -> Select:
    return select(ShiftScheduleWeek).where(
        ShiftScheduleWeek.organization_id == office.organization_id,
        ShiftScheduleWeek.office_id == office.id,
        ShiftScheduleWeek.week_start == week_start,
    )


async def _lock_week(db: AsyncSession, office: Office, week_start: date, *, expected=None) -> ShiftScheduleWeek:
    created = await db.scalar(pg_insert(ShiftScheduleWeek).values(
        organization_id=office.organization_id, office_id=office.id, week_start=week_start,
        status="draft",
    ).on_conflict_do_nothing(
        index_elements=["organization_id", "office_id", "week_start"],
    ).returning(ShiftScheduleWeek.id))
    query = _week_query(office, week_start).with_for_update().execution_options(populate_existing=True)
    week = (await db.scalars(query)).one()
    _expect_version(expected, None if created else week)
    return week


def _expect_version(payload, week):
    if (payload and "expected_updated_at" in payload.model_fields_set
            and payload.expected_updated_at != (week.updated_at if week else None)):
        raise ConflictError("Draf berubah. Muat ulang sebelum menyimpan.")


Cell = tuple[UUID, ...] | None  # Empty tuple is OFF. None removes the cell.
Cells = dict[tuple[UUID, date], Cell]


async def _saved_cells(
    db: AsyncSession, office: Office, scope: Subquery, start: date, end: date, *, check_transfer=False
) -> Cells:
    query = select(EmployeeDailyShift).where(
        EmployeeDailyShift.organization_id == office.organization_id,
        EmployeeDailyShift.employee_id.in_(select(scope.c.id)),
        EmployeeDailyShift.work_date.between(start, end),
    )
    # Copy needs the previous ID solely to detect transfers and require reselection.
    if not check_transfer:
        query = query.where(EmployeeDailyShift.shift_id.is_(None) | EmployeeDailyShift.shift_id.in_(
            select(Shift.id).where(Shift.office_id == office.id, Shift.organization_id == office.organization_id)
        ))
    rows = list(await db.scalars(query))
    cells = {
        (row.employee_id, row.work_date): (
            (row.shift_id, *(UUID(extra) for extra in row.additional_shift_ids)) if row.shift_id else ()
        )
        for row in rows
    }
    if not check_transfer:
        extras = {value for ids in cells.values() for value in ids[1:]}
        if extras:
            allowed = set(await db.scalars(select(Shift.id).where(
                Shift.organization_id == office.organization_id, Shift.office_id == office.id,
                Shift.id.in_(extras),
            )))
            if extras != allowed:
                raise ConflictError("Template tambahan tidak sesuai lokasi.")
    return cells


async def _leave_types(db: AsyncSession, scope: Subquery, start: date, end: date):
    rows = await db.execute(select(
        LeaveAbsence, func.coalesce(LeaveRequest.leave_type, LeaveAbsence.leave_type),
    ).join(Employee, (Employee.id == LeaveAbsence.employee_id)
           & (Employee.organization_id == LeaveAbsence.organization_id))
    .outerjoin(LeaveRequest, (LeaveRequest.leave_absence_id == LeaveAbsence.id)
               & (LeaveRequest.employee_id == LeaveAbsence.employee_id)
               & (LeaveRequest.organization_id == LeaveAbsence.organization_id)
               & (LeaveRequest.status == "approved"))
    .where(
        LeaveAbsence.employee_id.in_(select(scope.c.id)), LeaveAbsence.status == "approved",
        LeaveAbsence.start_date <= end, LeaveAbsence.end_date >= start,
    ))
    return {
        (absence.employee_id, first + timedelta(days=offset)):
            kind if kind in {"annual", "permission", "sick"} else "approved_leave"
        for absence, kind in rows
        for first in [max(start, absence.start_date)]
        for offset in range((min(end, absence.end_date) - first).days + 1)
    }


async def _leave_days(db: AsyncSession, scope: Subquery, start: date, end: date):
    return set(await _leave_types(db, scope, start, end))


def _window(day: date, shift: Shift, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, shift.start_time, tzinfo=tz)
    end = datetime.combine(day, shift.end_time, tzinfo=tz)
    if shift.crosses_midnight or end <= start:
        end += timedelta(days=1)
    return start, end


def _validate_windows(cells: Cells, shifts_by_id: dict[UUID, Shift], tz: ZoneInfo):
    previous = {}
    for (person, day), ids in sorted(cells.items()):
        for shift_id in ids or ():
            if shift_id not in shifts_by_id:
                raise ValidationError("Template shift tidak tersedia di lokasi ini.")
            start, end = _window(day, shifts_by_id[shift_id], tz)
            if person in previous and previous[person] > start:
                raise ValidationError("Penugasan bertumpuk. Periksa juga shift malam tanggal sebelumnya.")
            previous[person] = end


def _encode(ids: Cell):
    if ids is None:
        return "clear"
    if len(ids) > 1:
        return list(map(str, ids))
    return str(ids[0]) if ids else None


def _decode(value) -> Cell:
    if value == "clear":
        return None
    if isinstance(value, list):
        return tuple(UUID(item) for item in value)
    return (UUID(value),) if value else ()


def _draft_cells(week: ShiftScheduleWeek | None) -> Cells:
    if week is None:
        return {}
    return {
        (UUID(employee_id), date.fromisoformat(day)): _decode(shift_id)
        for employee_id, days in week.draft_cells.items()
        for day, shift_id in days.items()
    }


async def scheduling_destinations(db: AsyncSession, office: Office) -> list[dict]:
    posts = (await db.execute(select(RosterPost.id, RosterPost.name).where(
        RosterPost.office_id == office.id, RosterPost.status == "active", RosterPost.service_line == "security",
    ).order_by(RosterPost.name))).all()
    areas = (await db.execute(select(CleaningArea.id, CleaningArea.name).where(
        CleaningArea.office_id == office.id, CleaningArea.status == "active",
    ).order_by(CleaningArea.name))).all()
    return [{"id": id_, "name": name, "service_line": line}
            for line, entries in (("security", posts), ("cleaning", areas))
            for id_, name in entries]


async def _staffing(db, office, policy_targets, services, coverage_cells, coverage_leave,
                     shift_by_id, options, week_start, *, publishing=False):
    week_end = week_start + timedelta(days=6)
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    tz = local_zone(office.timezone)
    coverage, target_warnings = [], []
    headcounts = {}
    for (employee_id, day), ids in coverage_cells.items():
        if (employee_id, day) in coverage_leave:
            continue
        for shift_id in ids or ():
            key = (services[employee_id], day, shift_id, None)
            headcounts.setdefault(key, set()).add(employee_id)
    if any(target.destination_id for target in policy_targets):
        roster = (await db.execute(select(RosterAssignment, CleaningAreaAssignment.cleaning_area_id)
            .outerjoin(CleaningAreaAssignment,
                (CleaningAreaAssignment.roster_assignment_id == RosterAssignment.id)
                & (CleaningAreaAssignment.status == "active"))
            .where(RosterAssignment.organization_id == office.organization_id,
                   RosterAssignment.office_id == office.id, RosterAssignment.employee_id.in_(services),
                   RosterAssignment.duty_date.between(week_start, week_end),
                   RosterAssignment.status.not_in(("cancelled", "replaced", "missed"))))).all()
        for duty, area_id in roster:
            duty_key = (duty.employee_id, duty.duty_date)
            ids = coverage_cells.get(duty_key) or ()
            shift_id = duty.shift_id if duty.shift_id in ids else None
            if not duty.shift_id:
                for sid in ids:
                    if sid in shift_by_id:
                        first, last = _window(duty.duty_date, shift_by_id[sid], tz)
                        if first <= duty.planned_start and duty.planned_end <= last:
                            shift_id = sid
                            break
            destination = area_id if duty.service_line == "cleaning" else duty.post_id
            if shift_id and destination and duty_key not in coverage_leave and duty.shift_id in (None, shift_id):
                key = (duty.service_line, duty.duty_date, shift_id, destination)
                headcounts.setdefault(key, set()).add(duty.employee_id)
    destinations = {entry["id"]: entry["name"] for entry in options}
    for target in policy_targets:
        shift = shift_by_id.get(target.shift_id)
        if shift is None or shift.status != "active":
            if publishing:
                raise ValidationError("Perbarui target dengan template aktif sebelum publikasi.")
            continue
        location = destinations.get(target.destination_id) if target.destination_id else target.service_line
        if location is None:
            if publishing:
                raise ValidationError("Perbarui kebutuhan pos atau area yang tidak aktif.")
            continue
        for day in days:
            count = len(headcounts.get((target.service_line, day, target.shift_id, target.destination_id), ()))
            coverage.append(MatrixCoverage(
                date=day, critical=target.critical, shift_id=target.shift_id, service_line=target.service_line,
                destination_id=target.destination_id, destination_name=location if target.destination_id else None,
                required=target.minimum_people, scheduled=count, shortage=max(0, target.minimum_people - count),
            ))
            if count < target.minimum_people:
                target_warnings.append(f"{day:%d/%m} · {location} · {shift.name} · {count}/{target.minimum_people} petugas")

    return coverage, target_warnings


async def get_matrix(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    office_id: UUID,
    week_start: date,
    search: str | None,
    service_line: str | None = None,
    destination_id: UUID | None = None,
    page: int,
    page_size: int,
) -> ShiftMatrixResponse:
    _require_monday(week_start)
    office = await _office_in_scope(db, ctx, office_id)
    week_end = week_start + timedelta(days=6)
    shifts = await _active_shifts(db, office)
    shift_by_id = {shift.id: shift for shift in shifts}

    employee_query = _employee_scope(ctx, office, search, service_line)
    options = await scheduling_destinations(db, office)
    if not _admin_scope(ctx):
        lead = await db.get(Employee, ctx.employee_id)
        options = [item for item in options if item["service_line"] == lead.service_line]
    if destination_id:
        selected = next((item for item in options if item["id"] == destination_id), None)
        if selected is None:
            raise NotFoundError("Pos atau area tidak tersedia.")
        duties = select(RosterAssignment.employee_id).where(
            RosterAssignment.office_id == office.id,
            RosterAssignment.service_line == selected["service_line"],
            RosterAssignment.duty_date.between(week_start, week_end),
            RosterAssignment.status.not_in(("cancelled", "replaced", "missed")),
        )
        if selected["service_line"] == "security":
            duties = duties.where(RosterAssignment.post_id == destination_id)
        else:
            duties = duties.join(
                CleaningAreaAssignment, CleaningAreaAssignment.roster_assignment_id == RosterAssignment.id,
            ).where(CleaningAreaAssignment.status == "active", CleaningAreaAssignment.cleaning_area_id == destination_id)
        employee_query = employee_query.where(Employee.id.in_(duties))
    employees, total = await base.paginate(
        db, employee_query.order_by(Employee.full_name, Employee.employee_number, Employee.id), page, page_size
    )
    scope = employee_query.subquery()
    scope_ids = set((await db.scalars(select(scope.c.id))).all())
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    week = await db.scalar(_week_query(office, week_start))
    published_cells = await _saved_cells(db, office, scope, week_start, week_end)
    draft = {key: value for key, value in _draft_cells(week).items() if key[0] in scope_ids}
    cells = {key: ids for key, ids in (published_cells | draft).items() if ids is not None}
    all_scope = _employee_scope(ctx, office).subquery()
    actor_ids = set((await db.scalars(select(all_scope.c.id))).all())
    has_draft = any(employee_id in actor_ids for employee_id, _ in _draft_cells(week))
    affected = draft if week and week.status == "published" else cells
    leave = await _leave_types(db, scope, week_start, week_end)

    # Keep historical/inactive shifts readable while excluding them from the picker.
    referenced_ids = {sid for source in (cells, published_cells) for ids in source.values() for sid in ids}
    missing_shifts = {value for value in referenced_ids if value and value not in shift_by_id}
    if missing_shifts:
        historical = (await db.scalars(select(Shift).where(
            Shift.organization_id == office.organization_id, Shift.office_id == office.id, Shift.id.in_(missing_shifts)
        ))).all()
        shift_by_id.update({shift.id: shift for shift in historical})

    tz = local_zone(office.timezone)
    now = datetime.now(tz)
    scheduled = {
        (person, day, sid)
        for (person, day), ids in published_cells.items()
        for sid in ids
        if week and week.status == "published" and sid in shift_by_id
        and (person, day) not in leave
        and _window(day, shift_by_id[sid], tz)[0] <= now
    }
    check_ins = await db.execute(select(
        AttendanceRecord.employee_id, AttendanceRecord.attendance_date,
        AttendanceRecord.shift_id, AttendanceRecord.actual_check_in,
    ).where(
        AttendanceRecord.employee_id.in_(select(scope.c.id)),
        AttendanceRecord.organization_id == office.organization_id,
        AttendanceRecord.office_id == office.id,
        AttendanceRecord.actual_check_in.is_not(None),
        AttendanceRecord.attendance_status.in_(("present", "late", "corrected")),
        AttendanceRecord.attendance_date.between(week_start, min(week_end, now.date())),
    ))
    attended = set()
    for person, day, template, actual in check_ins:
        ids = published_cells.get((person, day), ())
        if not template:
            for sid in ids:
                if sid in shift_by_id:
                    first, last = _window(day, shift_by_id[sid], tz)
                    if first <= actual < last:
                        template = sid
                        break
        if (person, day, template) in scheduled:
            attended.add((person, day, template))
    attended_past = len(attended)
    scheduled_past_count = len(scheduled)

    position_ids = {employee.position_id for employee in employees if employee.position_id}
    position_names = dict((await db.execute(
        select(Position.id, Position.name).where(Position.id.in_(position_ids))
    )).all()) if position_ids else {}
    roster_by_day = {}
    for assignment in await db.scalars(select(RosterAssignment).where(
        RosterAssignment.employee_id.in_(select(scope.c.id)),
        RosterAssignment.duty_date.between(week_start, week_end),
        RosterAssignment.status.not_in(("cancelled", "replaced")),
    )):
        roster_by_day.setdefault((assignment.employee_id, assignment.duty_date), []).append(assignment)

    warnings = {}
    incomplete = set()
    minutes = {}
    for employee_id in scope_ids:
        employee_warnings = {}
        workdays = []
        previous_end = None
        minutes[employee_id] = 0
        for day in days:
            key = (employee_id, day)
            issues = []
            if key not in cells and key not in leave:
                incomplete.add(employee_id)
                issues.append("Jadwal belum diisi")
            windows = []
            for sid in cells.get(key, ()):
                shift = shift_by_id.get(sid)
                if not shift:
                    issues.append("Template shift tidak tersedia di lokasi ini")
                    continue
                start, end = _window(day, shift, tz)
                windows.append((start, end))
                if key in leave:
                    issues.append("Shift bertepatan dengan izin atau cuti disetujui")
                else:
                    minutes[employee_id] += _paid_minutes(shift)
                    if previous_end and start < previous_end:
                        issues.append("Bertumpuk dengan shift sebelumnya")
                previous_end = end
                if shift.status != "active":
                    issues.append("Template shift sudah tidak aktif")
            if windows and key not in leave:
                workdays.append(day)
            if any(
                assignment.office_id != office.id or not any(
                    first <= assignment.planned_start and last >= assignment.planned_end
                    for first, last in windows
                ) for assignment in roster_by_day.get(key, ())
            ):
                issues.append("Jadwal berbeda dengan penugasan roster")
            if issues:
                employee_warnings[day.isoformat()] = list(dict.fromkeys(issues))
        if len(workdays) == 7:
            employee_warnings.setdefault(week_end.isoformat(), []).append("Terjadwal 7 hari berturut-turut")
        limit = office.weekly_scheduled_minutes_limit
        if limit and minutes[employee_id] > limit:
            employee_warnings.setdefault(workdays[-1].isoformat(), []).append(
                f"Jam kerja terjadwal melebihi batas mingguan lokasi ({limit // 60} jam {limit % 60} menit)"
            )
        if employee_warnings:
            warnings[employee_id] = employee_warnings

    rows = [
        ShiftMatrixRow(
            employee_id=employee.id,
            employee_number=employee.employee_number,
            full_name=employee.full_name,
            position_name=position_names.get(employee.position_id),
            cells={day.isoformat(): (cells[employee.id, day] or (None,))[0]
                   for day in days if (employee.id, day) in cells},
            shift_ids={day.isoformat(): list(cells[employee.id, day])
                       for day in days if (employee.id, day) in cells},
            leave_types={day.isoformat(): leave[employee.id, day]
                         for day in days if (employee.id, day) in leave},
            leave_dates=[day for day in days if (employee.id, day) in leave],
            warnings=warnings.get(employee.id, {}),
            total_minutes=minutes[employee.id],
            overtime_minutes=max(0, minutes[employee.id] - (office.weekly_scheduled_minutes_limit or minutes[employee.id])),
        )
        for employee in employees
    ]

    target_warnings = []
    policy_targets = SchedulingPolicy.model_validate(office.scheduling_policy).staffing_targets
    coverage = []
    policy_targets = [target for target in policy_targets
                      if (not service_line or service_line == target.service_line)
                      and (not destination_id or destination_id == target.destination_id)
                      and (_admin_scope(ctx) or target.service_line == lead.service_line)]
    if policy_targets:
        services = dict((await db.execute(select(all_scope.c.id, all_scope.c.service_line))).all())
        coverage_cells = cells
        coverage_leave = leave
        # Search and pagination should not change staffing totals within the authorized team.
        if search or service_line or destination_id:
            coverage_cells = await _saved_cells(db, office, all_scope, week_start, week_end)
            coverage_cells.update({key: value for key, value in _draft_cells(week).items() if key[0] in actor_ids})
            coverage_leave = await _leave_days(db, all_scope, week_start, week_end)
        coverage, target_warnings = await _staffing(
            db, office, policy_targets, services, coverage_cells, coverage_leave,
            shift_by_id, options, week_start,
        )
    follow_up = []
    if week and week.published_at:
        opened = select(ShiftExceptionRequest).where(
            ShiftExceptionRequest.week_id == week.id, ShiftExceptionRequest.status == "approved",
            ShiftExceptionRequest.follow_up_closed_at.is_(None),
        )
        if not _admin_scope(ctx):
            opened = opened.where(ShiftExceptionRequest.requested_by == ctx.user.id)
        for item in await db.scalars(opened):
            follow_up.extend(row for row in item.shortages if
                             (_admin_scope(ctx) or row["service_line"] == lead.service_line)
                             and (not service_line or row["service_line"] == service_line)
                             and (not destination_id or row["destination_id"] == str(destination_id)))

    return ShiftMatrixResponse(
        coverage=coverage, destinations=options, follow_up=follow_up,
        coverage_warnings=target_warnings,
        office_id=office.id,
        office_name=office.name,
        week_start=week_start,
        week_end=week_end,
        status=week.status if week and not has_draft else "draft",
        published_at=week.published_at if week else None,
        updated_at=week.updated_at if week else None,
        today=now.date(),
        affected_employees=len({employee_id for employee_id, _ in affected}),
        shifts=[
            ShiftMatrixShift(
                id=shift.id,
                name=shift.name,
                code=shift.code,
                start_time=shift.start_time,
                end_time=shift.end_time,
                crosses_midnight=shift.crosses_midnight,
                break_duration_minutes=shift.break_duration_minutes,
                paid_minutes=_paid_minutes(shift),
                active=shift.status == "active",
            )
            for shift in shift_by_id.values()
        ],
        rows=rows,
        kpi=ShiftMatrixKpi(
            total_employees=total,
            total_minutes=sum(minutes.values()),
            incomplete_employees=len(incomplete),
            review_employees=len(warnings),
            attendance_rate=(attended_past / scheduled_past_count) if scheduled_past_count else None,
            scheduled_past=scheduled_past_count,
            attended_past=attended_past,
        ),
        total=total,
        page=page,
        page_size=page_size,
        pages=base.pages(total, page_size),
    )


async def _templates(db, office, cells, requested):
    references = set(requested) | {sid for ids in cells.values() for sid in ids or ()}
    shifts = await db.scalars(select(Shift).where(
        Shift.id.in_(references), Shift.organization_id == office.organization_id,
        Shift.office_id == office.id,
    ).order_by(Shift.id).with_for_update(read=True).execution_options(populate_existing=True))
    return {shift.id: shift for shift in shifts}


async def validate_changes(db, office, scope, changes: Cells, *, published_only=False):
    if not any(changes.values()):
        return
    days = [day for _, day in changes]
    rules = await load_constraints(
        db, office, scope, min(days), max(days), published_only=published_only,
    )
    rules.validate(changes)


async def upsert_cell(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftMatrixCellUpdate,
    request: Request | None = None,
) -> ShiftMatrixCellResponse:
    office = await _office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    employee = await db.scalar(_employee_scope(ctx, office).where(Employee.id == payload.employee_id))
    if not employee:
        raise NotFoundError("Employee not found in this office")
    week_start = payload.work_date - timedelta(days=payload.work_date.weekday())
    week = await _lock_week(db, office, week_start, expected=payload)
    ids = payload.shift_ids if payload.shift_ids is not None else ([payload.shift_id] if payload.shift_id else [])
    chosen = None if payload.clear else ()
    if ids:
        scope = _employee_scope(ctx, office).where(Employee.id == employee.id).subquery()
        rules = await load_constraints(db, office, scope, payload.work_date, payload.work_date)
        if any(sid not in rules.templates for sid in ids):
            raise ValidationError("Shift not found or inactive")
        chosen = tuple(sorted(ids, key=lambda sid: rules.templates[sid].start_time))
        rules.validate({(employee.id, payload.work_date): chosen})
    employee_key = str(employee.id)
    updated_days = dict(week.draft_cells.get(employee_key, {}))
    updated_days[payload.work_date.isoformat()] = _encode(chosen)
    week.draft_cells = {**week.draft_cells, employee_key: updated_days}
    week.updated_at = datetime.now(UTC)
    await log_audit(
        db, ctx, action="shift_matrix.cell_updated", resource_type="employee_daily_shift",
        organization_id=office.organization_id,
        after={
            "employee_id": str(employee.id),
            "work_date": payload.work_date.isoformat(),
            "shift_id": str(chosen[0]) if chosen else None,
            "shift_ids": list(map(str, chosen or ())),
            "clear": payload.clear,
        },
        request=request,
    )
    return ShiftMatrixCellResponse(
        employee_id=employee.id, work_date=payload.work_date, shift_id=chosen[0] if chosen else None,
        shift_ids=list(chosen or ()), clear=payload.clear, updated_at=week.updated_at,
    )


async def generate_week(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftMatrixGenerateRequest,
    request: Request | None = None,
) -> ShiftMatrixGenerateResponse:
    _require_monday(payload.week_start)
    office = await _office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    shifts = await _active_shifts(db, office)
    if not shifts:
        raise ValidationError("Belum ada shift aktif untuk membuat jadwal")
    shift = next((shift for shift in shifts if payload.shift_id in (None, shift.id)), None)
    if shift is None and not payload.copy_previous:
        raise ValidationError("Shift not found or inactive")

    week = (
        await db.scalar(_week_query(office, payload.week_start)) if payload.preview
        else await _lock_week(db, office, payload.week_start, expected=payload)
    )
    if payload.preview:
        _expect_version(payload, week)
    employee_query = _employee_scope(ctx, office, payload.search, payload.service_line)
    if payload.employee_ids is not None:
        employee_query = employee_query.where(Employee.id.in_(payload.employee_ids))
    scope = employee_query.subquery()
    employee_ids = (await db.scalars(select(scope.c.id))).all()
    end = payload.week_start + timedelta(days=6)
    occupied = await _saved_cells(db, office, scope, payload.week_start, end)
    scoped = set(employee_ids)
    occupied.update({key: value for key, value in _draft_cells(week).items() if key[0] in scoped})
    leave = await _leave_days(db, scope, payload.week_start, end)
    changes = {key: dict(days) for key, days in week.draft_cells.items()} if week else {}
    previous = {}
    if payload.copy_previous:
        previous_start = payload.week_start - timedelta(days=7)
        previous_week = await db.scalar(_week_query(office, previous_start))
        if previous_week is None or previous_week.status != "published":
            raise ValidationError("Jadwal minggu sebelumnya belum terbit.")
        previous = await _saved_cells(db, office, scope, previous_start, payload.week_start - timedelta(days=1), check_transfer=True)
    active_ids = {candidate.id for candidate in shifts}
    filled = 0
    generated = {}
    for employee_id in employee_ids:
        for offset in range(7):
            day = payload.week_start + timedelta(days=offset)
            key = (employee_id, day)
            if occupied.get(key) is not None or key in leave:
                continue
            target_shift = (shift.id,) if shift and offset in payload.workdays else ()
            if payload.copy_previous:
                previous_key = (employee_id, day - timedelta(days=7))
                if offset not in payload.workdays or previous_key not in previous:
                    continue
                target_shift = previous[previous_key]
                if not set(target_shift).issubset(active_ids):
                    raise ValidationError("Lokasi berubah atau template tidak aktif. Pilih ulang shift di lokasi tujuan.")
            changes.setdefault(str(employee_id), {})[day.isoformat()] = _encode(target_shift)
            occupied[key] = target_shift
            generated[key] = target_shift
            filled += 1

    await validate_changes(db, office, scope, generated)
    if payload.preview:
        return ShiftMatrixGenerateResponse(filled=filled)
    if payload.expected_filled is not None and filled != payload.expected_filled:
        raise ConflictError("Jumlah sel kosong berubah. Periksa pratinjau kembali.")
    if filled:
        week.draft_cells = changes
        week.updated_at = datetime.now(UTC)
    await log_audit(
        db, ctx, action="shift_matrix.generated", resource_type="shift_schedule_week",
        organization_id=office.organization_id,
        after={
            "office_id": str(office.id),
            "week_start": payload.week_start.isoformat(),
            "filled": filled,
        },
        request=request,
    )
    return ShiftMatrixGenerateResponse(filled=filled)


async def _publication_cells(db, office, week, scope, changes, start, end):
    """Validate the final scoped schedule, including both adjacent overnight boundaries."""
    covered = {key[0] for key in changes}
    if any(not start <= day <= end for _, day in changes):
        raise ConflictError("Draf tidak sesuai minggu yang akan diterbitkan.")
    if covered:
        # Serialize changes that cross the office or week boundary for the same person.
        await db.execute(select(Employee.id).where(
            Employee.organization_id == office.organization_id, Employee.id.in_(covered),
        ).order_by(Employee.id).with_for_update())
        current = set(await db.scalars(select(scope.c.id).where(scope.c.id.in_(covered))))
        if current != covered:
            raise ConflictError("Penempatan berubah. Periksa kembali jadwal.")
    saved = await _saved_cells(db, office, scope, start - timedelta(days=1), end + timedelta(days=1),
                               check_transfer=True)
    existing = {key: ids for key, ids in saved.items()
                if key[0] in covered or (week.status != "published" and start <= key[1] <= end)}
    all_ids = {sid for ids in [*existing.values(), *changes.values()] for sid in ids or ()}
    templates = await _templates(db, office, existing, all_ids)
    if templates.keys() != all_ids:
        raise ConflictError("Template jadwal tidak sesuai lokasi penugasan.")
    effective = existing | changes
    for key, ids in effective.items():
        if not ids:
            continue
        if len(ids) != len(set(ids)):
            raise ValidationError("Template shift ganda pada hari yang sama.")
        if (key in changes or (week.status != "published" and start <= key[1] <= end)) and any(
            templates[sid].status != "active" for sid in ids
        ):
            raise ValidationError("Ganti template shift yang sudah tidak aktif sebelum menerbitkan.")
    tz = local_zone(office.timezone)
    _validate_windows(effective, templates, tz)
    leave = await _leave_days(db, scope, start, end)
    now = datetime.now(UTC)
    updates = {key for key, ids in changes.items() if existing.get(key) != ids}
    if any(changes[key] for key in updates & leave):
        raise ConflictError("Penugasan bertentangan dengan izin yang telah disetujui.")
    await validate_changes(db, office, scope, changes, published_only=True)
    for key in updates:
        if week.status == "published" and any(
            _window(key[1], templates[sid], tz)[0] <= now for sid in existing.get(key) or ()
        ):
            raise ConflictError("Shift yang telah dimulai tidak dapat diubah.")
    if updates:
        from sqlalchemy import tuple_
        locked = await db.scalar(select(AttendanceRecord.id).where(
            AttendanceRecord.organization_id == office.organization_id,
            tuple_(AttendanceRecord.employee_id, AttendanceRecord.attendance_date).in_(updates),
        ).limit(1))
        assigned = await db.scalar(select(RosterAssignment.id).where(
            RosterAssignment.organization_id == office.organization_id,
            tuple_(RosterAssignment.employee_id, RosterAssignment.duty_date).in_(updates),
            RosterAssignment.status.notin_(("cancelled", "replaced")),
            (RosterAssignment.planned_start <= now) | RosterAssignment.attendance_record_id.is_not(None),
        ).limit(1))
        if locked or assigned:
            raise ConflictError("Penugasan berjalan atau sudah memiliki bukti kehadiran.")
    return effective, templates, leave


async def publish_week(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftMatrixPublishRequest,
    request: Request | None = None,
    *, approved_employee_ids: set[UUID] | None = None,
    submitted_by: TenantContext | None = None,
    approved_shortages: list[dict] | None = None,
) -> ShiftMatrixPublishResponse:
    _require_monday(payload.week_start)
    office = await _office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    office = await db.scalar(select(Office).where(
        Office.id == office.id, Office.organization_id == office.organization_id,
        Office.deleted_at.is_(None), Office.status == "active",
    ).with_for_update(key_share=True).execution_options(populate_existing=True))
    if not office:
        raise ConflictError("Lokasi tidak aktif.")
    week = await _lock_week(db, office, payload.week_start)
    if payload.expected_updated_at and payload.expected_updated_at != week.updated_at:
        raise ConflictError("Jadwal berubah. Muat ulang dan periksa sebelum menerbitkan.")
    changes = _draft_cells(week)
    if week.status == "published" and not changes:
        return ShiftMatrixPublishResponse(status="published", published_at=week.published_at)
    if week.status == "published" and not payload.expected_updated_at:
        raise ConflictError("Muat ulang versi jadwal sebelum menerbitkan revisi.")
    if approved_employee_ids is not None and (not submitted_by or not can_decide_exceptions(ctx, office)):
        raise ForbiddenError("Persetujuan HR diperlukan.")
    scope = _employee_scope(submitted_by or ctx, office).subquery()
    employee_ids = set((await db.scalars(select(scope.c.id))).all())
    if approved_employee_ids is not None:
        if not approved_employee_ids or not approved_employee_ids.issubset(employee_ids):
            raise ConflictError("Cakupan tim berubah. Ajukan ulang pengecualian.")
        employee_ids = approved_employee_ids
    end = payload.week_start + timedelta(days=6)
    # A moved or inactive employee no longer belongs to this office schedule.
    # Remove those entries from the publish set without writing their effective shifts.
    eligible_changes = {key: value for key, value in changes.items() if key[0] in employee_ids}
    if not _admin_scope(submitted_by or ctx):
        if not eligible_changes:
            raise ValidationError("Tim ini belum memiliki perubahan jadwal.")
        if week.status != "published":
            # Legacy draf rows already in the effective table would become visible
            # office-wide if a PIC were allowed to flip this week to published.
            legacy = await db.scalar(select(EmployeeDailyShift.id).where(
                EmployeeDailyShift.employee_id.in_(select(EmployeeOffice.employee_id).where(
                    EmployeeOffice.office_id == office.id,
                    EmployeeOffice.organization_id == office.organization_id,
                )),
                EmployeeDailyShift.work_date.between(payload.week_start, end),
            ).limit(1))
            if legacy:
                raise ConflictError("Minta HR menerbitkan jadwal lama lokasi ini terlebih dahulu.")
    if approved_employee_ids is not None and {key[0] for key in eligible_changes} != approved_employee_ids:
        raise ConflictError("Cakupan tim berubah. Ajukan ulang pengecualian.")
    if not changes and not await _saved_cells(db, office, scope, payload.week_start, end):
        raise ValidationError("Isi jadwal sebelum menerbitkan.")
    effective, templates, leave = await _publication_cells(
        db, office, week, scope, eligible_changes, payload.week_start, end,
    )
    is_hr = can_decide_exceptions(ctx, office)
    policy = SchedulingPolicy.model_validate(office.scheduling_policy)
    limit = office.weekly_scheduled_minutes_limit
    owner = submitted_by or ctx
    targets = policy.staffing_targets
    shortages = []
    if targets and not _admin_scope(owner):
        lead = await db.get(Employee, owner.employee_id)
        targets = [t for t in targets if t.service_line == lead.service_line]
    if targets:
        services = dict((await db.execute(select(scope.c.id, scope.c.service_line))).all())
        final_cells = await _saved_cells(db, office, scope, payload.week_start, end)
        final_cells.update(eligible_changes)
        shifts = await _templates(db, office, final_cells, {t.shift_id for t in targets})
        coverage, _ = await _staffing(
            db, office, targets, services, final_cells, leave, shifts,
            await scheduling_destinations(db, office), payload.week_start, publishing=True,
        )
        shortages = [row.model_dump(mode="json") for row in coverage if row.shortage]
        critical = next((row for row in shortages if row["critical"]), None)
        if critical:
            raise ValidationError(
                f"Kebutuhan kritis {critical['destination_name'] or critical['service_line']} "
                f"{critical['date']} hanya terisi {critical['scheduled']}/{critical['required']}."
            )
    if approved_employee_ids is not None and shortages != approved_shortages:
        raise ConflictError("Kebutuhan personel berubah. Ajukan ulang persetujuan.")
    affected_ids = {employee_id for employee_id, _ in eligible_changes}
    over_limit = False
    if not is_hr and policy.require_weekly_limit_approval and limit and eligible_changes:
        totals = dict.fromkeys(affected_ids, 0)
        for key, ids in effective.items():
            employee_id, day = key
            if employee_id in affected_ids and key not in leave and payload.week_start <= day <= end:
                totals[employee_id] += sum(_paid_minutes(templates[sid]) for sid in ids or ())
        over_limit = any(total > limit for total in totals.values())
    if approved_employee_ids is None and (shortages or over_limit):
        reason = (payload.reason or "").strip()
        if len(reason) < 3:
            raise ValidationError("Isi alasan untuk meminta persetujuan atas kekurangan personel atau batas jam.")
        requested_ids = sorted(str(employee_id) for employee_id in affected_ids)
        existing = await db.scalar(select(ShiftExceptionRequest).where(
            ShiftExceptionRequest.week_id == week.id,
            ShiftExceptionRequest.requested_by == ctx.user.id,
            ShiftExceptionRequest.expected_updated_at == week.updated_at,
            ShiftExceptionRequest.status == "pending",
        ))
        if existing is not None and (existing.employee_ids != requested_ids or existing.shortages != shortages):
            raise ConflictError("Cakupan tim atau kebutuhan berubah. Simpan ulang draf.")
        if existing is None:
            existing = ShiftExceptionRequest(
                week_id=week.id, requested_by=ctx.user.id, expected_updated_at=week.updated_at,
                employee_ids=requested_ids, reason=reason, status="pending", shortages=shortages,
            )
            db.add(existing)
            await db.flush()
            await log_audit(
                db, ctx, action="shift_matrix.exception_requested", resource_type="shift_exception_request",
                resource_id=existing.id, organization_id=office.organization_id,
                after={"office_id": str(office.id), "week_start": payload.week_start.isoformat(),
                       "affected": len(affected_ids), "shortages": shortages, "reason": reason},
                request=request,
            )
        return ShiftMatrixPublishResponse(status="pending_approval", request_id=existing.id,
                                          published_at=week.published_at, shortages=shortages)
    from sqlalchemy import delete, tuple_
    cleared = [key for key, ids in eligible_changes.items() if ids is None]
    if cleared:
        await db.execute(delete(EmployeeDailyShift).where(
            EmployeeDailyShift.organization_id == office.organization_id,
            tuple_(EmployeeDailyShift.employee_id, EmployeeDailyShift.work_date).in_(cleared),
        ))
    rows = [
        {"organization_id": office.organization_id, "employee_id": employee_id, "work_date": day,
             "shift_id": ids[0] if ids else None, "additional_shift_ids": [str(sid) for sid in ids[1:]],
             "updated_by": ctx.user.id}
        for (employee_id, day), ids in eligible_changes.items() if ids is not None
    ]
    for chunk in _chunks(rows, INSERT_CHUNK_SIZE):
        stmt = pg_insert(EmployeeDailyShift).values(chunk)
        await db.execute(stmt.on_conflict_do_update(
            index_elements=["employee_id", "work_date"],
            set_={"shift_id": stmt.excluded.shift_id, "additional_shift_ids": stmt.excluded.additional_shift_ids,
                  "updated_by": ctx.user.id, "updated_at": func.now()},
        ))
    published_at = datetime.now(UTC)
    week.status = "published"
    week.published_at = published_at
    from app.schedules.response_api import notify_publication

    await notify_publication(db, office, eligible_changes, published_at)
    opened = select(ShiftExceptionRequest).where(
        ShiftExceptionRequest.week_id == week.id, ShiftExceptionRequest.status == "approved",
        ShiftExceptionRequest.follow_up_closed_at.is_(None),
    )
    if not _admin_scope(owner):
        opened = opened.where(ShiftExceptionRequest.requested_by == owner.user.id)
    for previous in await db.scalars(opened):
        if previous.shortages:
            previous.follow_up_closed_at = published_at
    from app.guard import weekly_planning

    week.patrol_draft_published_at = (
        published_at if await weekly_planning.has_active_patterns(db, office.id, payload.week_start) else None
    )
    week.published_by = ctx.user.id
    week.updated_at = published_at
    preserve_other_drafts = not _admin_scope(ctx) or approved_employee_ids is not None
    week.draft_cells = (
        {employee_id: days for employee_id, days in week.draft_cells.items()
         if UUID(employee_id) not in employee_ids}
        if preserve_other_drafts else {}
    )
    await log_audit(
        db, ctx, action="shift_matrix.published", resource_type="shift_schedule_week",
        organization_id=office.organization_id,
        after={
            "office_id": str(office.id), "week_start": payload.week_start.isoformat(),
            "changed_cells": len(eligible_changes), "out_of_scope_cells": len(changes) - len(eligible_changes),
        },
        request=request,
    )
    return ShiftMatrixPublishResponse(status="published", published_at=published_at)
