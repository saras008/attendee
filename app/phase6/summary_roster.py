from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, select

from app.models.entities import (
    AttendanceRecord, Employee, EmployeeDailyShift, EmployeeOffice, EmployeeShiftAssignment, LeaveAbsence,
    Office, RosterAssignment, Shift, ShiftScheduleWeek,
)

STATUSES = ("present", "on_leave", "pending_review", "not_started", "not_checked_in", "absent")


def counts():
    return dict.fromkeys(("scheduled", *STATUSES), 0)


def shift_window(day, starts, ends, overnight, zone, default_zone):
    try:
        tz = ZoneInfo(zone)
    except ZoneInfoNotFoundError:
        tz = default_zone
    return (datetime.combine(day, starts, tz),
            datetime.combine(day + timedelta(days=int(overnight or ends <= starts)), ends, tz))


async def roster_coverage(db, employee_scope, sites, start, end, now, service_line):
    valid = ("assigned", "checked_in", "checked_out", "completed", "missed")
    roster_query = select(
        RosterAssignment.employee_id, RosterAssignment.office_id, RosterAssignment.duty_date,
        RosterAssignment.planned_start, RosterAssignment.planned_end, RosterAssignment.attendance_record_id,
        RosterAssignment.shift_id, Employee.full_name,
    ).join(Employee, Employee.id == RosterAssignment.employee_id).where(
        RosterAssignment.employee_id.in_(employee_scope), RosterAssignment.office_id.in_(sites),
        RosterAssignment.duty_date.between(start, end), RosterAssignment.status.in_(valid),
    )
    if service_line:
        roster_query = roster_query.where(RosterAssignment.service_line == service_line)
    shifts = [tuple(row) for row in await db.execute(roster_query)]

    # Published daily shifts fill holes in the operational roster at their primary site.
    published = select(
        EmployeeDailyShift.employee_id, Office.id, EmployeeDailyShift.work_date,
        Shift.start_time, Shift.end_time, Shift.crosses_midnight, Shift.id, Office.timezone,
        Employee.full_name,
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
            RosterAssignment.status.in_(valid),
        ).exists(),
    )
    existing_days = {(row[0], row[2]) for row in shifts}
    for employee, office, day, starts, ends, overnight, shift_id, zone, name in await db.execute(published):
        existing_days.add((employee, day))
        if shift_id is not None:
            window = shift_window(day, starts, ends, overnight, zone, now.tzinfo)
            shifts.append((employee, office, day, *window, None, shift_id, name))

    effective = select(
        EmployeeShiftAssignment.employee_id, Office.id, EmployeeShiftAssignment.effective_from,
        EmployeeShiftAssignment.effective_until, Shift.start_time, Shift.end_time,
        Shift.crosses_midnight, Shift.id, Office.timezone, Employee.full_name,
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
        RosterAssignment.status.in_(valid),
    ))
    existing_days.update((employee, day) for employee, day in roster_days)
    for employee, office, first, last, starts, ends, overnight, shift_id, zone, name in await db.execute(effective):
        day = max(first, start)
        while day <= min(last, end):
            if (employee, day) not in existing_days:
                existing_days.add((employee, day))
                window = shift_window(day, starts, ends, overnight, zone, now.tzinfo)
                shifts.append((employee, office, day, *window, None, shift_id, name))
            day += timedelta(days=1)

    daily = defaultdict(counts)
    by_site = defaultdict(counts)
    snapshot_rows = []
    if not shifts:
        return daily, by_site, snapshot_rows

    employees = {row[0] for row in shifts}
    records = (await db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.employee_id.in_(employees), AttendanceRecord.office_id.in_(sites),
        AttendanceRecord.attendance_date.between(start, end),
        AttendanceRecord.actual_check_in.is_not(None),
        AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
    ).order_by(AttendanceRecord.actual_check_in, AttendanceRecord.id))).all()
    records_by_id = {record.id: record for record in records}
    grouped = defaultdict(list)
    for record in records:
        grouped[(record.employee_id, record.office_id, record.attendance_date)].append(record)
    leaves = defaultdict(list)
    for employee, starts, ends in await db.execute(select(
        LeaveAbsence.employee_id, LeaveAbsence.start_date, LeaveAbsence.end_date,
    ).where(
        LeaveAbsence.employee_id.in_(employees), LeaveAbsence.status == "approved",
        LeaveAbsence.start_date <= end, LeaveAbsence.end_date >= start,
    )):
        leaves[employee].append((starts, ends))

    # Reserve linked records first, then match each unlinked record to at most one shift.
    used = {row[5] for row in shifts if row[5] in records_by_id}
    for employee, office, day, starts, ends, linked, shift, name in sorted(
        shifts, key=lambda row: (row[3], row[0], row[1]),
    ):
        record = records_by_id.get(linked)
        if record and (record.employee_id, record.office_id, record.attendance_date) != (employee, office, day):
            record = None
        if record is None:
            candidates = [record for record in grouped[(employee, office, day)]
                          if record.id not in used and record.shift_id in (None, shift)
                          and starts - timedelta(hours=2) <= record.actual_check_in < ends]
            record = min(candidates, default=None, key=lambda record: abs(record.actual_check_in - starts))
            if record:
                used.add(record.id)
        if record:
            state = ("pending_review" if record.attendance_status == "pending_review"
                     or record.approval_status == "pending" else "present")
        elif any(first <= day <= last for first, last in leaves[employee]):
            state = "on_leave"
        elif now < starts:
            state = "not_started"
        else:
            state = "absent" if now >= ends else "not_checked_in"
        daily[day]["scheduled"] += 1
        daily[day][state] += 1
        by_site[(office, day)]["scheduled"] += 1
        by_site[(office, day)][state] += 1
        if day == end:
            snapshot_rows.append({"employee_name": name, "office_id": office, "starts_at": starts,
                                  "ends_at": ends, "status": state})
    return daily, by_site, snapshot_rows
