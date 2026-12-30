from collections import defaultdict
from datetime import datetime, timedelta

from sqlalchemy import and_, func, select

from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceRecord, CompanyHoliday, Employee, EmployeeDailyShift, EmployeeOffice,
    EmployeeScheduleAssignment, EmployeeShiftAssignment, LeaveAbsence, LeaveRequest, WorkSchedule, WorkScheduleDay,
    Office, RosterAssignment, Shift, ShiftScheduleWeek,
)

STATUSES = ("present", "on_leave", "pending_review", "not_started", "not_checked_in", "absent")
ACTIVE_ROSTER_STATUSES = ("assigned", "checked_in", "checked_out", "completed", "missed")


def counts():
    return dict.fromkeys(("scheduled", *STATUSES), 0)


def shift_window(day, starts, ends, overnight, zone, default_zone):
    tz = local_zone(zone, default_zone)
    return (datetime.combine(day, starts, tz),
            datetime.combine(day + timedelta(days=int(overnight or ends <= starts)), ends, tz))


async def fixed_calendar_rows(db, employee_scope, sites, start, end, existing_days, now, detail_rows):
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
                               employee.service_line, None, zone, rule.grace_period_minutes))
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
        RosterAssignment.shift_id, Employee.full_name, Employee.service_line,
        RosterAssignment.post_id, Office.timezone, Shift.grace_period_minutes,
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
        Shift, and_(Shift.id == EmployeeDailyShift.shift_id, Shift.organization_id == EmployeeDailyShift.organization_id),
    ).join(ShiftScheduleWeek, and_(
        ShiftScheduleWeek.office_id == Office.id, ShiftScheduleWeek.organization_id == Office.organization_id,
        EmployeeDailyShift.work_date >= ShiftScheduleWeek.week_start,
        EmployeeDailyShift.work_date <= ShiftScheduleWeek.week_start + 6,
        ShiftScheduleWeek.status == "published",
    )).where(
        EmployeeDailyShift.employee_id.in_(employee_scope), Office.id.in_(sites),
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
            shifts.append((employee, office, day, *window, None, shift_id, name, line, None, zone, grace))
    return shifts


async def _effective_template_shifts(db, employee_scope, sites, start, end, existing_days, now):
    query = select(
        EmployeeShiftAssignment.employee_id, Office.id, EmployeeShiftAssignment.effective_from,
        EmployeeShiftAssignment.effective_until, Shift.start_time, Shift.end_time,
        Shift.crosses_midnight, Shift.id, Office.timezone, Employee.full_name, Employee.service_line,
        Shift.grace_period_minutes,
    ).select_from(EmployeeShiftAssignment).join(Employee, Employee.id == EmployeeShiftAssignment.employee_id).join(
        EmployeeOffice, and_(EmployeeOffice.employee_id == Employee.id, EmployeeOffice.is_primary.is_(True)),
    ).join(Office, Office.id == EmployeeOffice.office_id).join(
        Shift, and_(Shift.id == EmployeeShiftAssignment.shift_id, Shift.organization_id == EmployeeShiftAssignment.organization_id),
    ).where(
        EmployeeShiftAssignment.employee_id.in_(employee_scope), Office.id.in_(sites),
        EmployeeShiftAssignment.effective_from <= end, EmployeeShiftAssignment.effective_until >= start,
    ).order_by(EmployeeShiftAssignment.effective_from.desc(), EmployeeShiftAssignment.created_at.desc())
    # A roster in another office still overrides the primary-office template.
    roster_days = await db.execute(select(RosterAssignment.employee_id, RosterAssignment.duty_date).where(
        RosterAssignment.employee_id.in_(employee_scope), RosterAssignment.duty_date.between(start, end),
        RosterAssignment.status.in_((*ACTIVE_ROSTER_STATUSES, "replaced")),
    ))
    existing_days.update((employee, day) for employee, day in roster_days)
    shifts = []
    for employee, office, first, last, starts, ends, overnight, shift_id, zone, name, line, grace in await db.execute(query):
        day = max(first, start)
        while day <= min(last, end):
            if (employee, day) not in existing_days:
                existing_days.add((employee, day))
                window = shift_window(day, starts, ends, overnight, zone, now.tzinfo)
                shifts.append((employee, office, day, *window, None, shift_id, name, line, None, zone, grace))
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
    existing_days = {(row[0], row[2]) for row in shifts}
    shifts.extend(await _published_daily_shifts(
        db, employee_scope, sites, start, end, existing_days, now, detail_rows,
    ))
    shifts.extend(await _effective_template_shifts(
        db, employee_scope, sites, start, end, existing_days, now,
    ))
    if include_calendar:
        shifts.extend(await fixed_calendar_rows(db, employee_scope, sites, start, end, existing_days, now, detail_rows))

    daily = defaultdict(counts)
    by_site = defaultdict(counts)
    snapshot_rows = []
    running_rows = []
    if not shifts:
        return daily, by_site, snapshot_rows, running_rows

    employees = {row[0] for row in shifts}
    records = (await db.scalars(select(AttendanceRecord).where(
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

    # Reserve linked records first, then match each unlinked record to at most one shift.
    used = {row[5] for row in shifts if row[5] in records_by_id}
    for row in sorted(shifts, key=lambda row: (row[3], row[0], row[1])):
        employee, office, day, starts, ends, _linked, shift, name, line, destination, zone, grace = row
        record = _match_record(row, records_by_id, grouped, used)
        leave_kind = next((kind for first, last, kind in leaves.get(employee, ()) if first <= day <= last), None)
        if record:
            state = "pending_review" if record.attendance_status == "pending_review" or record.approval_status == "pending" else "present"
        elif leave_kind is not None:
            state = "on_leave"
        elif now < starts:
            state = "not_started"
        else:
            state = "absent" if now >= ends + timedelta(minutes=60) else "not_checked_in"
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
        if day == end or running:
            snapshot_rows.append({"employee_name": name, "office_id": office, "starts_at": starts,
                                  "ends_at": ends, "status": state, "timezone": zone})
        if running:
            running_rows.append({
                "employee_id": employee, "employee_name": name, "office_id": office,
                "shift_id": shift, "service_line": line, "destination_id": destination,
                "starts_at": starts, "ends_at": ends, "duty_date": day,
                "status": state, "timezone": zone, "grace_minutes": grace or 0,
            })
    return daily, by_site, snapshot_rows, running_rows
