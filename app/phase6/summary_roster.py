from collections import defaultdict
from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import and_, func, select

from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceRecord,
    BkoAssignment,
    CompanyHoliday,
    DriverTransfer,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    EmployeeScheduleAssignment,
    EmployeeShiftAssignment,
    LeaveAbsence,
    LeaveRequest,
    Office,
    RosterAssignment,
    Shift,
    ShiftScheduleWeek,
    WorkSchedule,
    WorkScheduleDay,
)
from app.permissions.context import EMPLOYEE_READ_ROLES, SQUAD_LEADER, TenantContext
from app.phase6.relief_coverage import live_slots, relief_links
from app.phase6.report_modes import report_permissions

STATUSES = ("present", "on_leave", "pending_review", "not_started", "not_checked_in", "absent")
ACTIVE_ROSTER_STATUSES = ("assigned", "checked_in", "checked_out", "completed", "missed")


RosterSelection = Literal[
    "scheduled", "present", "on_leave", "pending_review", "not_started",
    "not_checked_in", "absent", "running", "not_checked_in_overdue",
]
ROSTER_PAGE_SIZE = 50


def overdue(row: dict, now: datetime) -> bool:
    """Only called for running shifts."""
    return (row["status"] == "not_checked_in"
            and now >= row["starts_at"] + timedelta(minutes=row["grace_minutes"]))


def roster_details(ctx: TenantContext, scheduled: list[dict], running: list[dict],
                   selection: RosterSelection, page: int, now: datetime) -> dict:
    if SQUAD_LEADER in ctx.roles and not report_permissions(ctx)["reports.personal_detail"]:
        return {"roster_details_allowed": False, "roster_rows": [], "roster_pages": 0}

    if selection == "running":
        rows = running
    elif selection == "not_checked_in_overdue":
        rows = [row for row in running if overdue(row, now)]
    elif selection == "scheduled":
        rows = scheduled
    else:
        rows = [row for row in scheduled if row["status"] == selection]

    start = (page - 1) * ROSTER_PAGE_SIZE
    show_names = bool(ctx.roles & EMPLOYEE_READ_ROLES)
    visible = [
        {
            "employee_name": row["employee_name"] if show_names else "Petugas",
            **{key: row[key] for key in ("office_id", "starts_at", "ends_at", "status", "timezone")},
        }
        for row in rows[start:start + ROSTER_PAGE_SIZE]
    ]
    return {
        "roster_details_allowed": True,
        "roster_rows": visible,
        "roster_pages": (len(rows) + ROSTER_PAGE_SIZE - 1) // ROSTER_PAGE_SIZE,
    }


def counts():
    return dict.fromkeys(("scheduled", *STATUSES), 0)


def shift_window(day, starts, ends, overnight, zone, default_zone):
    tz = local_zone(zone, default_zone)
    return (datetime.combine(day, starts, tz),
            datetime.combine(day + timedelta(days=int(overnight or ends <= starts)), ends, tz))


async def fixed_calendar_rows(db, employee_scope, sites, start, end, existing_days, now, detail_rows, *, load_overrides):
    """Fill unassigned dates only. Explicit rosters, published OFF and shift templates win."""
    assignment = EmployeeScheduleAssignment
    schedule = WorkSchedule
    weekday = WorkScheduleDay
    query = (
        select(assignment, schedule, weekday, Employee, Office.id, Office.timezone)
        .select_from(assignment)
        .join(Employee, Employee.id == assignment.employee_id)
        .join(EmployeeOffice, and_(
            EmployeeOffice.employee_id == Employee.id, EmployeeOffice.is_primary.is_(True),
        ))
        .join(Office, Office.id == EmployeeOffice.office_id)
        .join(schedule, schedule.id == assignment.schedule_id)
        .join(weekday, weekday.schedule_id == schedule.id)
        .where(
            assignment.employee_id.in_(employee_scope), Office.id.in_(sites),
            assignment.effective_from <= end, assignment.effective_until >= start,
            schedule.schedule_type == "fixed", schedule.status == "active",
            schedule.effective_from <= end, schedule.effective_until >= start,
        )
        .order_by(assignment.effective_from.desc(), assignment.created_at.desc())
    )
    rows = (await db.execute(query)).all()
    if not rows:
        return []
    if load_overrides:
        await _include_roster_days(db, employee_scope, start, end, existing_days)
    holidays = set((await db.execute(select(
        CompanyHoliday.organization_id, CompanyHoliday.holiday_date,
    ).where(
        CompanyHoliday.organization_id.in_({row[0].organization_id for row in rows}),
        CompanyHoliday.status == "active", CompanyHoliday.holiday_date.between(start, end),
    ))).all())
    result = []
    for assigned, calendar, rule, employee, office, zone in rows:
        day = max(start, assigned.effective_from, calendar.effective_from)
        day += timedelta(days=(rule.weekday - day.weekday()) % 7)
        while day <= min(end, assigned.effective_until, calendar.effective_until):
            key = (employee.id, day)
            off = not rule.is_working_day or (assigned.organization_id, day) in holidays
            if key not in existing_days and off:
                existing_days.add(key)
                if detail_rows is not None:
                    detail_rows.append((employee.id, office, day, None, None, None, "off", None))
            elif key not in existing_days and rule.start_time and rule.end_time:
                existing_days.add(key)
                window = shift_window(day, rule.start_time, rule.end_time, False, calendar.timezone or zone, now.tzinfo)
                result.append((employee.id, office, day, *window, None, None, employee.full_name,
                               employee.service_line, None, zone, rule.grace_period_minutes, None))
            day += timedelta(days=7)
    return result


async def _roster_shifts(db, employee_scope, sites, start, end, service_line):
    query = select(
        RosterAssignment.employee_id, RosterAssignment.office_id, RosterAssignment.duty_date,
        RosterAssignment.planned_start, RosterAssignment.planned_end, func.coalesce(
            RosterAssignment.attendance_record_id,
            select(AttendanceRecord.id).where(
                AttendanceRecord.roster_assignment_id == RosterAssignment.id,
                AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
            ).correlate(RosterAssignment).limit(1).scalar_subquery(),
        ),
        RosterAssignment.shift_id, Employee.full_name, RosterAssignment.service_line,
        RosterAssignment.post_id, Office.timezone, Shift.grace_period_minutes, RosterAssignment.id,
    ).join(Employee, Employee.id == RosterAssignment.employee_id).join(
        Office, Office.id == RosterAssignment.office_id,
    ).outerjoin(Shift, and_(
        Shift.id == RosterAssignment.shift_id, Shift.organization_id == RosterAssignment.organization_id,
    )).where(
        RosterAssignment.employee_id.in_(employee_scope), RosterAssignment.office_id.in_(sites),
        RosterAssignment.duty_date.between(start, end), RosterAssignment.status.in_(ACTIVE_ROSTER_STATUSES),
    )
    if service_line:
        query = query.where(RosterAssignment.service_line == service_line)
    return [tuple(row) for row in await db.execute(query)]


async def _published_daily_shifts(db, employee_scope, sites, start, end, existing_days, now, detail_rows):
    """Published daily shifts fill holes in the operational roster at their primary site."""
    query = select(
        EmployeeDailyShift.employee_id, Office.id, EmployeeDailyShift.work_date,
        Shift.start_time, Shift.end_time, Shift.crosses_midnight, Shift.id, Office.timezone,
        Employee.full_name, Employee.service_line, Shift.grace_period_minutes,
    ).select_from(EmployeeDailyShift).join(Employee, Employee.id == EmployeeDailyShift.employee_id).join(
        EmployeeOffice, and_(EmployeeOffice.employee_id == Employee.id, EmployeeOffice.is_primary.is_(True)),
    ).join(Office, Office.id == EmployeeOffice.office_id).outerjoin(
        Shift, and_(EmployeeDailyShift.includes_shift(Shift.id), Shift.organization_id == EmployeeDailyShift.organization_id),
    ).join(ShiftScheduleWeek, and_(
        ShiftScheduleWeek.office_id == Office.id, ShiftScheduleWeek.organization_id == Office.organization_id,
        EmployeeDailyShift.work_date >= ShiftScheduleWeek.week_start,
        EmployeeDailyShift.work_date <= ShiftScheduleWeek.week_start + 6,
        ShiftScheduleWeek.status == "published",
    )).where(
        EmployeeDailyShift.employee_id.in_(employee_scope), Office.id.in_(sites),
        EmployeeDailyShift.shift_id.is_(None) | (Shift.office_id == Office.id),
        EmployeeDailyShift.work_date.between(start, end),
        ~select(RosterAssignment.id).where(
            RosterAssignment.employee_id == EmployeeDailyShift.employee_id,
            RosterAssignment.duty_date == EmployeeDailyShift.work_date,
            RosterAssignment.status.in_((*ACTIVE_ROSTER_STATUSES, "replaced")),
        ).exists(),
    )
    shifts = []
    for employee, office, day, starts, ends, overnight, shift_id, zone, name, line, grace in await db.execute(query):
        existing_days.add((employee, day))
        if shift_id is None and detail_rows is not None:
            detail_rows.append((employee, office, day, None, None, None, "off", None))
        if shift_id is not None:
            window = shift_window(day, starts, ends, overnight, zone, now.tzinfo)
            shifts.append((employee, office, day, *window, None, shift_id, name, line, None, zone, grace, None))
    return shifts


async def _include_roster_days(db, employee_scope, start, end, existing_days):
    # A roster in another office still overrides the primary-office template.
    roster_days = await db.execute(select(RosterAssignment.employee_id, RosterAssignment.duty_date).where(
        RosterAssignment.employee_id.in_(employee_scope), RosterAssignment.duty_date.between(start, end),
        RosterAssignment.status.in_((*ACTIVE_ROSTER_STATUSES, "replaced")),
    ))
    existing_days.update((employee, day) for employee, day in roster_days)


async def _effective_template_shifts(db, employee_scope, sites, start, end, existing_days, now):
    query = select(
        EmployeeShiftAssignment.employee_id, Office.id, EmployeeShiftAssignment.effective_from,
        EmployeeShiftAssignment.effective_until, Shift.start_time, Shift.end_time,
        Shift.crosses_midnight, Shift.id, Office.timezone, Employee.full_name, Employee.service_line,
        Shift.grace_period_minutes,
    ).select_from(EmployeeShiftAssignment).join(Employee, Employee.id == EmployeeShiftAssignment.employee_id).join(
        Office, Office.id == EmployeeShiftAssignment.office_id
    ).join(
        Shift, and_(Shift.id == EmployeeShiftAssignment.shift_id, Shift.office_id == Office.id, Shift.organization_id == EmployeeShiftAssignment.organization_id),
    ).where(
        EmployeeShiftAssignment.employee_id.in_(employee_scope), Office.id.in_(sites),
        EmployeeShiftAssignment.effective_from <= end, EmployeeShiftAssignment.effective_until >= start,
    ).order_by(EmployeeShiftAssignment.effective_from.desc(), EmployeeShiftAssignment.created_at.desc())
    templates = (await db.execute(query)).all()
    if not templates:
        # No fallback candidates yet. Calendar rows may still require overrides.
        return None
    await _include_roster_days(db, employee_scope, start, end, existing_days)
    shifts = []
    for employee, office, first, last, starts, ends, overnight, shift_id, zone, name, line, grace in templates:
        day = max(first, start)
        while day <= min(last, end):
            if (employee, day) not in existing_days:
                existing_days.add((employee, day))
                window = shift_window(day, starts, ends, overnight, zone, now.tzinfo)
                shifts.append((employee, office, day, *window, None, shift_id, name, line, None, zone, grace, None))
            day += timedelta(days=1)
    return shifts


async def _approved_leaves(db, employees, start, end):
    leaves = defaultdict(list)
    for employee, starts, ends, kind in await db.execute(select(
        LeaveAbsence.employee_id, LeaveAbsence.start_date, LeaveAbsence.end_date,
        func.coalesce(LeaveRequest.leave_type, LeaveAbsence.leave_type),
    ).select_from(LeaveAbsence).outerjoin(LeaveRequest, and_(
        LeaveRequest.leave_absence_id == LeaveAbsence.id,
        LeaveRequest.employee_id == LeaveAbsence.employee_id,
        LeaveRequest.organization_id == LeaveAbsence.organization_id,
        LeaveRequest.status == "approved",
    )).where(
        LeaveAbsence.employee_id.in_(employees), LeaveAbsence.status == "approved",
        LeaveAbsence.start_date <= end, LeaveAbsence.end_date >= start,
    )):
        leaves[employee].append((starts, ends, kind))
    return leaves


async def _pending_leaves(db, employees, start, end):
    pending = defaultdict(list)
    query = select(LeaveRequest.employee_id, LeaveRequest.start_date, LeaveRequest.end_date).join(
        Employee, and_(
            Employee.id == LeaveRequest.employee_id,
            Employee.organization_id == LeaveRequest.organization_id,
        )
    ).where(
        LeaveRequest.employee_id.in_(employees), LeaveRequest.status == "pending",
        LeaveRequest.start_date <= end, LeaveRequest.end_date >= start,
    )
    for employee, first, last in await db.execute(query):
        pending[employee].append((first, last))
    return pending


def _match_record(row, records_by_id, grouped, used):
    employee, office, day, starts, ends, linked, shift = row[:7]
    record = records_by_id.get(linked)
    if record and (record.employee_id, record.office_id, record.attendance_date) != (employee, office, day):
        record = None
    if record is None:
        candidates = [record for record in grouped[(employee, office, day)]
                      if record.roster_assignment_id is None and record.id not in used and record.shift_id in (None, shift)
                      and starts - timedelta(hours=2) <= record.actual_check_in < ends]
        record = min(candidates, default=None, key=lambda record: abs(record.actual_check_in - starts))
        if record:
            used.add(record.id)
    return record


async def roster_coverage(db, employee_scope, sites, start, end, now, service_line, *, include_calendar=False, detail_rows=None):
    shifts = await _roster_shifts(db, employee_scope, sites, start, end, service_line)
    running_ids = [row[-1] for row in shifts if row[3] <= now < row[4]]
    links = await relief_links(db, running_ids, sites)
    additional = set(await db.scalars(
        select(RosterAssignment.id).join(BkoAssignment, and_(
            BkoAssignment.id == RosterAssignment.bko_assignment_id,
            BkoAssignment.organization_id == RosterAssignment.organization_id,
            BkoAssignment.office_id == RosterAssignment.office_id,
            BkoAssignment.replacement_employee_id == RosterAssignment.employee_id,
        )).where(
            RosterAssignment.id.in_(running_ids), BkoAssignment.replaces_employee_id.is_(None),
            BkoAssignment.status != "cancelled",
        )
    )) if running_ids else set()
    explicit_count = len(shifts)
    existing_days = {(row[0], row[2]) for row in shifts}
    shifts.extend(await _published_daily_shifts(
        db, employee_scope, sites, start, end, existing_days, now, detail_rows,
    ))
    templates = await _effective_template_shifts(
        db, employee_scope, sites, start, end, existing_days, now,
    )
    shifts.extend(templates or ())
    if include_calendar:
        shifts.extend(await fixed_calendar_rows(
            db, employee_scope, sites, start, end, existing_days, now, detail_rows,
            load_overrides=templates is None,
        ))

    if len(shifts) > explicit_count:
        transfers = dict((await db.execute(select(DriverTransfer.employee_id, DriverTransfer.effective_date).where(
            DriverTransfer.employee_id.in_({row[0] for row in shifts[explicit_count:]}),
            DriverTransfer.applied_at.is_not(None),
        ))).all())
        inferred = []
        for row in shifts[explicit_count:]:
            line = "manpower" if row[0] in transfers and row[2] < transfers[row[0]] else row[8]
            if not service_line or line == service_line:
                inferred.append((*row[:8], line, *row[9:]))
        shifts[explicit_count:] = inferred

    daily = defaultdict(counts)
    by_site = defaultdict(counts)
    snapshot_rows = []
    running_rows = []
    if not shifts:
        return daily, by_site, snapshot_rows, running_rows

    from app.attendance.repositories import record_service_filter
    from app.attendance.services.sync_queue import unresolved_duties

    employees = {row[0] for row in shifts}
    records = (await db.scalars(select(AttendanceRecord).where(
        record_service_filter(service_line),
        AttendanceRecord.employee_id.in_(employees), AttendanceRecord.office_id.in_(sites),
        AttendanceRecord.attendance_date.between(start, end),
        AttendanceRecord.assignment_review_required.is_(False),
        AttendanceRecord.actual_check_in.is_not(None),
        AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
    ).order_by(AttendanceRecord.actual_check_in, AttendanceRecord.id))).all()
    records_by_id = {record.id: record for record in records}
    grouped = defaultdict(list)
    for record in records:
        grouped[(record.employee_id, record.office_id, record.attendance_date)].append(record)
    leaves = await _approved_leaves(db, employees, start, end)

    # A pending decision can defer absence, but never fills a staffing slot.
    cutoff = now - timedelta(minutes=60)
    ended = [row for row in shifts if row[4] <= cutoff]
    pending = await _pending_leaves(db, {row[0] for row in ended}, start, end) if ended else {}
    duty_ids = {row[-1] for row in ended if row[-1] is not None}
    unresolved = await unresolved_duties(db, duty_ids, now) if duty_ids else set()

    # Reserve linked records first, then match each unlinked record to at most one shift.
    used = {row[5] for row in shifts if row[5] in records_by_id}
    for row in sorted(shifts, key=lambda row: (row[3], row[0], row[1])):
        employee, office, day, starts, ends, _linked, shift, name, line, destination, zone, grace, duty_id = row
        record = _match_record(row, records_by_id, grouped, used)
        leave_kind = next((kind for first, last, kind in leaves.get(employee, ()) if first <= day <= last), None)
        if record:
            state = "pending_review" if record.attendance_status == "pending_review" or record.approval_status == "pending" else "present"
        elif leave_kind is not None:
            state = "on_leave"
        elif now < starts:
            state = "not_started"
        elif ends > cutoff:
            state = "not_checked_in"
        elif duty_id in unresolved or any(first <= day <= last for first, last in pending.get(employee, ())):
            state = "pending_review"
        else:
            state = "absent"
        if detail_rows is not None:
            detail_state = state
            if state == "on_leave" and leave_kind in {"annual", "sick", "permission"}:
                detail_state = leave_kind
            detail_rows.append((employee, office, day, starts, ends, shift, detail_state, record.id if record else None))
        daily[day]["scheduled"] += 1
        daily[day][state] += 1
        by_site[(office, day)]["scheduled"] += 1
        by_site[(office, day)][state] += 1
        running = starts <= now < ends
        if day == end:
            snapshot_rows.append({"employee_name": name, "office_id": office, "starts_at": starts,
                                  "ends_at": ends, "status": state, "timezone": zone})
        if running:
            running_rows.append((duty_id, {
                "additional_bko": duty_id in additional,
                "employee_id": employee, "employee_name": name, "office_id": office,
                "shift_id": shift, "service_line": line, "destination_id": destination,
                "starts_at": starts, "ends_at": ends, "duty_date": day,
                "status": state, "timezone": zone, "grace_minutes": grace or 0,
            }, record))
    return daily, by_site, snapshot_rows, live_slots(running_rows, links, now)
