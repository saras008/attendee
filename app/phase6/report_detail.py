"""Build the personal views only from the authorized attendance and roster queries."""
from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select

from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceBreak,
    Department,
    Employee,
    Office,
    Organization,
    Position,
    Shift,
    User,
)
from app.models.entities import AttendanceRecord as Record
from app.models.entities import ReportOvertimeRequest as OT
from app.phase6.overtime_evidence import extra_minutes, final_work, overlap_exists, stale
from app.phase6.report_modes import report_permissions

CODES = {
    "present": "H", "late": "T", "pending_review": "P", "absent": "A",
    "on_leave": "I", "sick": "S", "annual": "C", "permission": "I",
    "off": "L", "not_started": "B", "not_checked_in": "M",
    "rejected": "D", "corrected": "K", "cancelled": "X",
}
LEGEND = {
    "H": "Tepat waktu", "T": "Terlambat", "P": "Perlu tinjauan", "A": "Alpa",
    "I": "Izin", "S": "Sakit", "C": "Cuti", "L": "Libur", "B": "Belum mulai",
    "M": "Belum check-in", "D": "Ditolak", "K": "Dikoreksi", "X": "Dibatalkan",
    "—": "Tanpa data",
}


async def personal_views(db, stmt, assignments, start, end, filtered, *, ctx):
    query = (
        stmt.group_by(None).order_by(None).with_only_columns(
            Record.service_line_at_entry, Record.applied_break_minutes, overlap_exists().label("overlap"),
            Record.id, Record.employee_id, Record.office_id, Record.attendance_date,
            Record.attendance_status, Record.approval_status, Record.shift_id,
            Record.scheduled_check_in, Record.scheduled_check_out,
            Record.actual_check_in, Record.actual_check_out, Record.late_minutes,
            Record.early_departure_minutes, Record.actual_work_minutes, Record.overtime_minutes,
            Record.roster_assignment_id, Record.assignment_review_required, Record.target_work_minutes,
        ).order_by(Record.attendance_date, Record.id)
    )
    records = {r.id: r for r in await db.execute(query)}
    rights = report_permissions(ctx)
    breaks = defaultdict(list)
    for key, first, last in await db.execute(select(
        AttendanceBreak.attendance_record_id, AttendanceBreak.started_at, AttendanceBreak.ended_at
    ).where(
        AttendanceBreak.attendance_record_id.in_(query.order_by(None).with_only_columns(Record.id)),
        AttendanceBreak.status == "closed", AttendanceBreak.ended_at.is_not(None),
    )):
        breaks[key].append((first, last))
    decisions = {o.record_id: (o, name) for o, name in await db.execute(
        select(OT, User.full_name).outerjoin(User, User.id == OT.decided_by)
        .where(OT.record_id.in_(query.order_by(None).with_only_columns(Record.id)))
    )}
    employee_ids = {r.employee_id for r in records.values()}
    offices = {r.office_id for r in records.values()}
    shifts = {r.shift_id for r in records.values()}
    for emp, office, _, _, _, shift, _, _ in assignments:
        employee_ids.add(emp)
        offices.add(office)
        shifts.add(shift)
    identities = {r.id: r for r in await db.execute(
        select(Employee.id, Employee.employee_number, Employee.full_name, Employee.service_line,
               Department.name.label("division"), Position.name.label("position"),
               Organization.name.label("organization"))
        .select_from(Employee).join(Organization, Organization.id == Employee.organization_id)
        .outerjoin(Department, Department.id == Employee.department_id)
        .outerjoin(Position, Position.id == Employee.position_id)
        .where(Employee.id.in_(employee_ids))
    )}
    places = {r.id: r for r in await db.execute(
        select(Office.id, Office.name, Office.timezone).where(Office.id.in_(offices))
    )}
    names = dict((await db.execute(select(Shift.id, Shift.name).where(Shift.id.in_(shifts)))).all())
    days = [(start + timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]
    people = {}
    entries = []
    late_dates = defaultdict(list)
    present_dates = defaultdict(set)

    def add(emp, office, day, begins, ends, shift, state, row):
        identity = identities[emp]
        place = places.get(office)
        zone = local_zone(place.timezone if place else None)
        def stamp(value):
            return value.astimezone(zone).replace(tzinfo=None).isoformat(timespec="minutes") if value else None

        key = str(emp)
        person = people.setdefault(key, {
            "id": key, "number": identity.employee_number, "name": identity.full_name,
            "organization": identity.organization, "division": identity.division, "position": identity.position,
            "worked_days": 0, "work_minutes": 0,
            "service": (row.service_line_at_entry if row else None) or identity.service_line, "cells": {}, "present": 0, "late": 0, "early": 0,
            "absent": 0, "leave": 0, "late_minutes": 0, "expected": 0, "matched": 0,
        })
        status = row.attendance_status if row else state
        code = CODES.get(status, "—")
        if state and state not in ("off", "annual", "sick", "permission", "on_leave"):
            person["expected"] += 1
            person["matched"] += int(state == "present")
        person["absent"] += int(code == "A")
        person["leave"] += int(code in ("C", "I", "S"))
        person["present"] += int(code in ("H", "T"))
        person["late"] += int(code == "T")
        if code in ("H", "T"):
            present_dates[key].add(day)
            if not row.overlap:
                person["work_minutes"] += row.actual_work_minutes or 0
        if code == "T":
            late_dates[key].append(day)
        if row:
            person["early"] += int(row.early_departure_minutes > 0)
            person["late_minutes"] += row.late_minutes
        person["cells"].setdefault(day.isoformat(), []).append(len(entries))
        decision, approver = decisions.get(row.id, (None, None)) if row else (None, None)
        extra = extra_minutes(row, breaks[row.id]) if row else None
        final = final_work(row) and not row.overlap
        changed = bool(decision and stale(row, decision.work_snapshot))
        mine = bool(decision and decision.requested_by == ctx.user.id)
        actionable = bool(final and row.overtime_minutes and not ctx.is_auditor
                          and row.service_line_at_entry != "driver")
        paid = (decision.approved_minutes if decision and decision.status == "approved" and final
                and not changed and decision.approved_minutes is not None
                and 0 < decision.approved_minutes <= row.overtime_minutes else None)
        actual = row.actual_work_minutes if row and not row.overlap else None
        entries.append({
            "record_id": str(row.id) if row else None,
            "assignment_id": str(row.roster_assignment_id) if row and row.roster_assignment_id else None,
            "review": bool(row and row.assignment_review_required),
            "extra": extra, "eligible": final,
            "requested": decision.requested_minutes if decision else None,
            "approved": decision.approved_minutes if decision else None,
            "decision": decision.status if decision else None,
            "approver": approver,
            "payroll": paid,
            "office_id": str(office) if office else None,
            "service_line": (row.service_line_at_entry if row else None) or identity.service_line,
            "overlap": bool(row and row.overlap),
            "actual": actual,
            "planned": row.target_work_minutes if row and row.target_work_minutes is not None else (
                max(0, int((ends-begins).total_seconds()//60)) if begins and ends else None),
            "regular": max(0, actual - extra) if actual is not None and extra is not None else None,
            "unapproved": row.overtime_minutes - (paid or 0) if final else None,
            "stale_decision": changed,
            "requested_by_me": mine,
            "can_request": actionable and (not decision or changed),
            "can_decide": bool(actionable and rights["reports.approve"] and not mine and not changed
                               and decision and decision.status == "pending" and ctx.employee_id != emp),
            "person": key, "date": day.isoformat(), "code": code, "office": place.name if place else None,
            "zone": zone.key, "shift": names.get(shift), "start": stamp(begins), "end": stamp(ends),
            "check_in": stamp(row.actual_check_in) if row else None,
            "check_out": stamp(row.actual_check_out) if row else None,
            "approval": row.approval_status if row else None,
            "work": row.actual_work_minutes if row else None,
            "late": row.late_minutes if row else None,
            "early": row.early_departure_minutes if row else None,
            "overtime": row.overtime_minutes if row and not row.overlap else None,
        })

    for emp, office, day, begins, ends, shift, state, record_id in assignments:
        record = records.pop(record_id, None)
        if filtered and not record:
            continue
        add(emp, office, day, begins, ends, shift, state, record)
    for r in records.values():
        add(r.employee_id, r.office_id, r.attendance_date, r.scheduled_check_in,
            r.scheduled_check_out, r.shift_id, None, r)
    for person in people.values():
        person["worked_days"] = len(present_dates[person["id"]])
        dates = sorted(late_dates[person["id"]])
        person["repeated"] = any((b - a).days < 30 for a, b in zip(dates, dates[2:]))
        person["rate"] = (round(100 * person["matched"] / person["expected"], 1)
                          if person["expected"] and not filtered else None)
        if filtered:
            person["expected"] = None
    return {"days": days, "legend": LEGEND, "entries": entries,
            "people": sorted(people.values(), key=lambda p: (p["name"], p["number"])),
            "late_people": sum(bool(v) for v in late_dates.values()),
            "repeated": sum(p["repeated"] for p in people.values())}

