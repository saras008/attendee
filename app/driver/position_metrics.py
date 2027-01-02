"""Contract snapshots keep occupancy, attendance and absences separate."""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import select

from app.driver.schedule import published
from app.models.entities import (
    AttendanceRecord,
    LeaveAbsence,
    ReportOvertimeRequest,
    RosterAssignment,
)


def position_counts(positions, assigned, scheduled, present, on_leave, ending, awaiting_pic):
    """All inputs are sets. Repeated sessions and overlapping duties count once."""
    return {
        "vacant": max(0, positions - len(assigned)),
        "scheduled": len(assigned & scheduled),
        "present": len(assigned & present),
        "on_leave": len(assigned & on_leave),
        "replacement_needed": len((assigned & on_leave) - present),
        "ending_in_30_days": len(assigned & ending),
        "awaiting_pic": awaiting_pic,
    }


async def position_metrics(db, org_id, day, sites, placement_ends):
    """Only assign actual attendance via the frozen contract identity, never by site alone."""
    if not sites:
        return {}
    people = set().union(*(assigned for _, _, assigned in sites))
    if not people:
        return {
            c.id: position_counts(terms["positions"], assigned, set(), set(), set(), set(), 0)
            for c, terms, assigned in sites
        }
    on_leave = set(
        await db.scalars(
            select(LeaveAbsence.employee_id).where(
                LeaveAbsence.organization_id == org_id,
                LeaveAbsence.employee_id.in_(people),
                LeaveAbsence.status == "approved",
                LeaveAbsence.start_date <= day,
                LeaveAbsence.end_date >= day,
            )
        )
    )
    scheduled = defaultdict(set)
    for office, employee in await db.execute(
        select(RosterAssignment.office_id, RosterAssignment.employee_id).where(
            RosterAssignment.organization_id == org_id,
            RosterAssignment.employee_id.in_(people),
            RosterAssignment.duty_date == day,
            RosterAssignment.service_line == "driver",
            RosterAssignment.status.in_(
                ("assigned", "checked_in", "checked_out", "completed", "missed")
            ),
        )
    ):
        scheduled[office].add(employee)
    for cell, shift, _ in await db.execute(published(org_id, day, day)):
        if cell.employee_id in people:
            scheduled[shift.office_id].add(cell.employee_id)
    present = defaultdict(set)
    waiting = defaultdict(int)
    record = AttendanceRecord
    overtime = ReportOvertimeRequest
    contract = record.policy_snapshot["driver_contract"].as_string()
    for key, office, employee, status, review in await db.execute(
        select(
            contract,
            record.office_id,
            record.employee_id,
            overtime.status,
            overtime.pic_review["state"].as_string(),
        )
        .outerjoin(overtime, overtime.record_id == record.id)
        .where(
            record.organization_id == org_id,
            record.employee_id.in_(people),
            contract.in_([str(c.id) for c, _, _ in sites]),
            record.service_line_at_entry == "driver",
            record.attendance_date == day,
            record.actual_check_in.is_not(None),
            record.check_in_status == "accepted",
            record.attendance_status.in_(("present", "late")),
            record.approval_status.not_in(("pending", "rejected")),
            record.assignment_review_required.is_(False),
        )
    ):
        present[key, office].add(employee)
        if status == "pending" and review == "waiting":
            waiting[key, office, employee] += 1
    ending = {
        person for person, end in placement_ends.items() if end and end <= day + timedelta(days=30)
    }
    return {
        c.id: position_counts(
            terms["positions"],
            assigned,
            scheduled[c.office_id],
            present[str(c.id), c.office_id],
            on_leave,
            assigned if c.end_date and c.end_date <= day + timedelta(days=30) else ending,
            sum(waiting[str(c.id), c.office_id, person] for person in assigned),
        )
        for c, terms, assigned in sites
    }
