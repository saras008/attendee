from collections.abc import Iterator
from datetime import date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request
from sqlalchemy import Select, func, select
from sqlalchemy.sql.selectable import Subquery
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendanceRecord, CleaningArea, CleaningAreaAssignment, Employee, EmployeeDailyShift, EmployeeOffice, LeaveAbsence, Office,
    Position, RosterAssignment, RosterPost, Shift, ShiftExceptionRequest, ShiftScheduleWeek,
)
from app.permissions.context import HR_ADMIN, OFFICE_ADMIN, SQUAD_LEADER, SUPERVISOR, TenantContext
from app.repositories import base, tenant
from app.repositories.employees import build_employee_query
from app.schedules.matrix_schemas import (
    ShiftMatrixCellResponse, ShiftMatrixCellUpdate, ShiftMatrixGenerateRequest, ShiftMatrixGenerateResponse,
    ShiftMatrixKpi, ShiftMatrixPublishRequest, ShiftMatrixPublishResponse, ShiftMatrixResponse, ShiftMatrixRow,
    ShiftMatrixShift, SchedulingPolicy,
)
from app.services.audit_service import log_audit

INSERT_CHUNK_SIZE = 1000


def _require_monday(week_start: date) -> None:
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


async def _active_shifts(db: AsyncSession, organization_id: UUID) -> list[Shift]:
    result = await db.scalars(
        select(Shift)
        .where(Shift.organization_id == organization_id, Shift.status == "active")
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


async def _lock_week(db: AsyncSession, office: Office, week_start: date) -> ShiftScheduleWeek:
    await db.execute(pg_insert(ShiftScheduleWeek).values(
        organization_id=office.organization_id, office_id=office.id, week_start=week_start,
        status="draft",
    ).on_conflict_do_nothing(
        index_elements=["organization_id", "office_id", "week_start"],
    ))
    return (await db.scalars(_week_query(office, week_start).with_for_update())).one()


async def _saved_cells(
    db: AsyncSession, scope: Subquery, start: date, end: date
) -> dict[tuple[UUID, date], UUID | None]:
    cells = await db.scalars(select(EmployeeDailyShift).where(
        EmployeeDailyShift.employee_id.in_(select(scope.c.id)),
        EmployeeDailyShift.work_date.between(start, end),
    ))
    return {(cell.employee_id, cell.work_date): cell.shift_id for cell in cells}


async def _leave_days(
    db: AsyncSession, scope: Subquery, start: date, end: date
) -> set[tuple[UUID, date]]:
    absences = await db.scalars(select(LeaveAbsence).where(
        LeaveAbsence.employee_id.in_(select(scope.c.id)),
        LeaveAbsence.status == "approved",
        LeaveAbsence.start_date <= end,
        LeaveAbsence.end_date >= start,
    ))
    return {
        (absence.employee_id, first + timedelta(days=offset))
        for absence in absences
        for first in [max(start, absence.start_date)]
        for offset in range((min(end, absence.end_date) - first).days + 1)
    }


def _window(day: date, shift: Shift, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, shift.start_time, tzinfo=tz)
    end = datetime.combine(day, shift.end_time, tzinfo=tz)
    if shift.crosses_midnight or end <= start:
        end += timedelta(days=1)
    return start, end


def _draft_cells(week: ShiftScheduleWeek | None) -> dict[tuple[UUID, date], UUID | None]:
    if week is None:
        return {}
    return {
        (UUID(employee_id), date.fromisoformat(day)): UUID(shift_id) if shift_id else None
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
    return [dict(id=id_, name=name, service_line=line)
            for line, entries in (("security", posts), ("cleaning", areas))
            for id_, name in entries]


async def get_matrix(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    office_id: UUID,
    week_start: date,
    search: str | None,
    service_line: str | None = None,
    page: int,
    page_size: int,
) -> ShiftMatrixResponse:
    _require_monday(week_start)
    office = await _office_in_scope(db, ctx, office_id)
    week_end = week_start + timedelta(days=6)
    shifts = await _active_shifts(db, office.organization_id)
    shift_by_id = {shift.id: shift for shift in shifts}

    employee_query = _employee_scope(ctx, office, search, service_line)
    employees, total = await base.paginate(
        db, employee_query.order_by(Employee.full_name, Employee.employee_number, Employee.id), page, page_size
    )
    scope = employee_query.subquery()
    scope_ids = set((await db.scalars(select(scope.c.id))).all())
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    week = await db.scalar(_week_query(office, week_start))
    published_cells = await _saved_cells(db, scope, week_start, week_end)
    draft = {key: value for key, value in _draft_cells(week).items() if key[0] in scope_ids}
    cells = published_cells | draft
    all_scope = _employee_scope(ctx, office).subquery()
    actor_ids = set((await db.scalars(select(all_scope.c.id))).all())
    has_draft = any(employee_id in actor_ids for employee_id, _ in _draft_cells(week))
    affected = draft if week and week.status == "published" else cells
    leave = await _leave_days(db, scope, week_start, week_end)

    # Keep historical/inactive shifts readable while excluding them from the picker.
    referenced_ids = set(cells.values()) | set(published_cells.values())
    missing_shifts = {value for value in referenced_ids if value and value not in shift_by_id}
    if missing_shifts:
        historical = (await db.scalars(select(Shift).where(
            Shift.organization_id == office.organization_id, Shift.id.in_(missing_shifts)
        ))).all()
        shift_by_id.update({shift.id: shift for shift in historical})

    try:
        tz = ZoneInfo(office.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        tz = ZoneInfo("Asia/Jakarta")
    now = datetime.now(tz)
    scheduled = {
        (employee_id, day)
        for (employee_id, day), shift_id in published_cells.items()
        if week and week.status == "published" and shift_id in shift_by_id
        and (employee_id, day) not in leave
        and _window(day, shift_by_id[shift_id], tz)[0] <= now
    }
    check_ins = await db.execute(select(
        AttendanceRecord.employee_id, AttendanceRecord.attendance_date
    ).where(
        AttendanceRecord.employee_id.in_(select(scope.c.id)),
        AttendanceRecord.office_id == office.id,
        AttendanceRecord.attendance_type == "check_in",
        AttendanceRecord.status != "rejected",
        AttendanceRecord.attendance_date.between(week_start, min(week_end, now.date())),
    ).distinct())
    attended_past = len(scheduled.intersection((employee_id, day) for employee_id, day in check_ins))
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
            shift = shift_by_id.get(cells.get(key))
            issues = []
            if key not in cells and key not in leave:
                incomplete.add(employee_id)
                issues.append("Jadwal belum diisi")
            window = _window(day, shift, tz) if shift else None
            if window and shift:
                start, end = window
                if key in leave:
                    issues.append("Shift bertepatan dengan cuti disetujui")
                else:
                    minutes[employee_id] += _paid_minutes(shift)
                    workdays.append(day)
                    if previous_end and start < previous_end:
                        issues.append("Bertumpuk dengan shift hari sebelumnya")
                previous_end = end
                if shift.status != "active":
                    issues.append("Template shift sudah tidak aktif")
            if any(
                window is None or assignment.office_id != office.id
                or assignment.planned_start < window[0] or assignment.planned_end > window[1]
                for assignment in roster_by_day.get(key, ())
            ):
                issues.append("Jadwal berbeda dengan penugasan roster")
            if issues:
                employee_warnings[day.isoformat()] = issues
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
            cells={day.isoformat(): cells[employee.id, day] for day in days if (employee.id, day) in cells},
            leave_dates=[day for day in days if (employee.id, day) in leave],
            warnings=warnings.get(employee.id, {}),
            total_minutes=minutes[employee.id],
        )
        for employee in employees
    ]

    target_warnings = []
    policy_targets = SchedulingPolicy.model_validate(office.scheduling_policy).staffing_targets
    if policy_targets and not search and not service_line:
        coverage_scope = all_scope
        if not _admin_scope(ctx):
            lead = await db.get(Employee, ctx.employee_id)
            policy_targets = [target for target in policy_targets if target.service_line == lead.service_line]
            coverage_scope = select(Employee.id, Employee.service_line).where(
                Employee.organization_id == office.organization_id, Employee.service_line == lead.service_line,
                Employee.status == "active", Employee.deleted_at.is_(None), _primary_office() == office.id,
            ).subquery()
        services = dict((await db.execute(select(coverage_scope.c.id, coverage_scope.c.service_line))).all())
        coverage_cells = cells
        coverage_leave = leave
        if not _admin_scope(ctx):
            baseline = await _saved_cells(db, coverage_scope, week_start, week_end) if week and week.status == "published" else {}
            coverage_cells = baseline | draft
            coverage_leave = await _leave_days(db, coverage_scope, week_start, week_end)
        headcounts = {}
        for (employee_id, day), shift_id in coverage_cells.items():
            if shift_id and (employee_id, day) not in coverage_leave:
                key = (services[employee_id], day, shift_id, None)
                headcounts.setdefault(key, set()).add(employee_id)
        if any(target.destination_id for target in policy_targets):
            roster = (await db.execute(select(RosterAssignment, CleaningAreaAssignment.cleaning_area_id)
                .outerjoin(CleaningAreaAssignment,
                    (CleaningAreaAssignment.roster_assignment_id == RosterAssignment.id)
                    & (CleaningAreaAssignment.status == "active"))
                .where(RosterAssignment.office_id == office.id, RosterAssignment.employee_id.in_(services),
                       RosterAssignment.duty_date.between(week_start, week_end),
                       RosterAssignment.status.not_in(("cancelled", "replaced", "missed"))))).all()
            for duty, area_id in roster:
                duty_key = (duty.employee_id, duty.duty_date)
                shift_id = coverage_cells.get(duty_key)
                destination = area_id if duty.service_line == "cleaning" else duty.post_id
                if shift_id and destination and duty_key not in coverage_leave and duty.shift_id in (None, shift_id):
                    key = (duty.service_line, duty.duty_date, shift_id, destination)
                    headcounts.setdefault(key, set()).add(duty.employee_id)
        destinations = {entry["id"]: entry["name"] for entry in await scheduling_destinations(db, office)}
        for target in policy_targets:
            shift = shift_by_id.get(target.shift_id)
            if shift is None or shift.status != "active":
                continue
            location = destinations.get(target.destination_id) if target.destination_id else target.service_line
            if location is None:
                continue
            for day in days:
                count = len(headcounts.get((target.service_line, day, target.shift_id, target.destination_id), ()))
                if count < target.minimum_people:
                    target_warnings.append(f"{day:%d/%m} · {location} · {shift.name} · {count}/{target.minimum_people} petugas")

    return ShiftMatrixResponse(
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
    if payload.shift_id is not None:
        shift = await db.get(Shift, payload.shift_id)
        if not shift or shift.organization_id != office.organization_id or shift.status != "active":
            raise ValidationError("Shift not found or inactive")

    week_start = payload.work_date - timedelta(days=payload.work_date.weekday())
    week = await _lock_week(db, office, week_start)
    employee_key = str(employee.id)
    updated_days = dict(week.draft_cells.get(employee_key, {}))
    updated_days[payload.work_date.isoformat()] = str(payload.shift_id) if payload.shift_id else None
    week.draft_cells = {**week.draft_cells, employee_key: updated_days}
    week.updated_at = datetime.now(timezone.utc)
    await log_audit(
        db, ctx, action="shift_matrix.cell_updated", resource_type="employee_daily_shift",
        organization_id=office.organization_id,
        after={
            "employee_id": str(employee.id),
            "work_date": payload.work_date.isoformat(),
            "shift_id": str(payload.shift_id) if payload.shift_id else None,
        },
        request=request,
    )
    return ShiftMatrixCellResponse(
        employee_id=employee.id, work_date=payload.work_date, shift_id=payload.shift_id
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
    shifts = await _active_shifts(db, office.organization_id)
    if not shifts:
        raise ValidationError("Belum ada shift aktif untuk membuat jadwal")
    shift = next((shift for shift in shifts if payload.shift_id in (None, shift.id)), None)
    if shift is None and not payload.copy_previous:
        raise ValidationError("Shift not found or inactive")

    week = (
        await db.scalar(_week_query(office, payload.week_start)) if payload.preview
        else await _lock_week(db, office, payload.week_start)
    )
    employee_query = _employee_scope(ctx, office, payload.search, payload.service_line)
    if payload.employee_ids is not None:
        employee_query = employee_query.where(Employee.id.in_(payload.employee_ids))
    scope = employee_query.subquery()
    employee_ids = (await db.scalars(select(scope.c.id))).all()
    end = payload.week_start + timedelta(days=6)
    occupied = await _saved_cells(db, scope, payload.week_start, end)
    occupied.update(_draft_cells(week))
    leave = await _leave_days(db, scope, payload.week_start, end)
    changes = {key: dict(days) for key, days in week.draft_cells.items()} if week else {}
    previous = {}
    if payload.copy_previous:
        previous_start = payload.week_start - timedelta(days=7)
        previous_week = await db.scalar(_week_query(office, previous_start))
        if previous_week is None or previous_week.status != "published":
            raise ValidationError("Jadwal minggu sebelumnya belum terbit.")
        previous = await _saved_cells(db, scope, previous_start, payload.week_start - timedelta(days=1))
    active_ids = {candidate.id for candidate in shifts}
    filled = 0
    for employee_id in employee_ids:
        for offset in range(7):
            day = payload.week_start + timedelta(days=offset)
            key = (employee_id, day)
            if key in occupied or key in leave:
                continue
            target_shift = shift.id if shift and offset in payload.workdays else None
            if payload.copy_previous:
                previous_key = (employee_id, day - timedelta(days=7))
                if offset not in payload.workdays or previous_key not in previous:
                    continue
                target_shift = previous[previous_key]
                if target_shift is not None and target_shift not in active_ids:
                    continue
            changes.setdefault(str(employee_id), {})[day.isoformat()] = str(target_shift) if target_shift else None
            filled += 1

    if payload.preview:
        return ShiftMatrixGenerateResponse(filled=filled)
    if payload.expected_filled is not None and filled != payload.expected_filled:
        raise ConflictError("Jumlah sel kosong berubah. Periksa pratinjau kembali.")
    if filled:
        week.draft_cells = changes
        week.updated_at = datetime.now(timezone.utc)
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


async def publish_week(
    db: AsyncSession,
    ctx: TenantContext,
    payload: ShiftMatrixPublishRequest,
    request: Request | None = None,
    *, approved_employee_ids: set[UUID] | None = None,
) -> ShiftMatrixPublishResponse:
    _require_monday(payload.week_start)
    office = await _office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    week = await _lock_week(db, office, payload.week_start)
    if payload.expected_updated_at and payload.expected_updated_at != week.updated_at:
        raise ConflictError("Jadwal berubah. Muat ulang dan periksa sebelum menerbitkan.")
    changes = _draft_cells(week)
    if week.status == "published" and not changes:
        return ShiftMatrixPublishResponse(status="published", published_at=week.published_at)
    scope = _employee_scope(ctx, office).subquery()
    employee_ids = set((await db.scalars(select(scope.c.id))).all())
    if approved_employee_ids is not None:
        employee_ids &= approved_employee_ids
    end = payload.week_start + timedelta(days=6)
    # A moved or inactive employee no longer belongs to this office schedule.
    # Remove those entries from the publish set without writing their effective shifts.
    eligible_changes = {key: value for key, value in changes.items() if key[0] in employee_ids}
    if not _admin_scope(ctx):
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
    if approved_employee_ids is not None and not eligible_changes:
        raise ConflictError("Cakupan tim berubah. Ajukan ulang pengecualian.")
    if not changes and not await _saved_cells(db, scope, payload.week_start, end):
        raise ValidationError("Isi jadwal sebelum menerbitkan.")
    active_ids = {shift.id for shift in await _active_shifts(db, office.organization_id)}
    if any(shift_id is not None and shift_id not in active_ids for shift_id in eligible_changes.values()):
        raise ValidationError("Ganti template shift yang sudah tidak aktif sebelum menerbitkan.")
    is_hr = can_decide_exceptions(ctx, office)
    policy = SchedulingPolicy.model_validate(office.scheduling_policy)
    limit = office.weekly_scheduled_minutes_limit
    if not is_hr and policy.require_weekly_limit_approval and limit and eligible_changes:
        effective = await _saved_cells(db, scope, payload.week_start, end)
        effective.update(eligible_changes)
        affected_ids = {employee_id for employee_id, _ in eligible_changes}
        leave = await _leave_days(db, scope, payload.week_start, end)
        shift_ids = {shift_id for shift_id in effective.values() if shift_id}
        durations = {shift.id: _paid_minutes(shift) for shift in await db.scalars(select(Shift).where(
            Shift.organization_id == office.organization_id, Shift.id.in_(shift_ids)
        ))}
        totals = dict.fromkeys(affected_ids, 0)
        for key, shift_id in effective.items():
            employee_id, _ = key
            if employee_id in affected_ids and key not in leave:
                totals[employee_id] += durations.get(shift_id, 0)
        if any(total > limit for total in totals.values()):
            reason = (payload.reason or "").strip()
            if len(reason) < 3:
                raise ValidationError("Isi alasan untuk meminta persetujuan HR atas batas jam mingguan.")
            requested_ids = sorted(str(employee_id) for employee_id in affected_ids)
            existing = await db.scalar(select(ShiftExceptionRequest).where(
                ShiftExceptionRequest.week_id == week.id,
                ShiftExceptionRequest.requested_by == ctx.user.id,
                ShiftExceptionRequest.expected_updated_at == week.updated_at,
                ShiftExceptionRequest.status == "pending",
            ))
            if existing is None:
                existing = ShiftExceptionRequest(
                    week_id=week.id, requested_by=ctx.user.id, expected_updated_at=week.updated_at,
                    employee_ids=requested_ids, reason=reason, status="pending",
                )
                db.add(existing)
                await db.flush()
                await log_audit(
                    db, ctx, action="shift_matrix.exception_requested", resource_type="shift_exception_request",
                    resource_id=existing.id, organization_id=office.organization_id, request=request,
                )
            return ShiftMatrixPublishResponse(status="pending_approval", request_id=existing.id,
                                              published_at=week.published_at)
    rows = [
        dict(organization_id=office.organization_id, employee_id=employee_id, work_date=day,
             shift_id=shift_id, updated_by=ctx.user.id)
        for (employee_id, day), shift_id in eligible_changes.items()
    ]
    for chunk in _chunks(rows, INSERT_CHUNK_SIZE):
        stmt = pg_insert(EmployeeDailyShift).values(chunk)
        await db.execute(stmt.on_conflict_do_update(
            index_elements=["employee_id", "work_date"],
            set_={"shift_id": stmt.excluded.shift_id, "updated_by": ctx.user.id, "updated_at": func.now()},
        ))
    published_at = datetime.now(timezone.utc)
    week.status = "published"
    week.published_at = published_at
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
