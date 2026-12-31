"""Tie a payroll decision to the reviewed shift and its immutable minute basis."""

from datetime import UTC

from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.models.entities import AttendanceRecord as Record


def overlap_exists():
    """A hidden duty can block payment but cannot reveal its identity in the report."""
    other = aliased(Record)
    return (
        select(other.id)
        .where(
            other.organization_id == Record.organization_id,
            other.employee_id == Record.employee_id,
            other.id != Record.id,
            other.attendance_status.notin_(("rejected", "cancelled")),
            other.actual_check_in < Record.actual_check_out,
            other.actual_check_out > Record.actual_check_in,
            Record.attendance_status.notin_(("rejected", "cancelled")),
        )
        .correlate(Record)
        .exists()
    )


def snapshot(row):
    def timestamp(value):
        return value.astimezone(UTC).isoformat() if value else None

    return {
        "employee": str(row.employee_id),
        "office": str(row.office_id),
        "assignment": str(row.roster_assignment_id) if row.roster_assignment_id else None,
        "date": str(row.attendance_date),
        "start": timestamp(row.scheduled_check_in),
        "end": timestamp(row.scheduled_check_out),
        "in": timestamp(row.actual_check_in),
        "out": timestamp(row.actual_check_out),
        "target": row.target_work_minutes,
        "break": row.applied_break_minutes,
        "work": row.actual_work_minutes,
        "eligible": row.overtime_minutes,
    }


def stale(row, stored):
    return stored != snapshot(row)


def final_work(row):
    return bool(
        row
        and row.actual_check_in
        and row.actual_check_out
        and row.actual_check_out > row.actual_check_in
        and row.attendance_status in ("present", "late", "corrected")
        and row.approval_status not in ("pending", "rejected")
        and not row.assignment_review_required
        and 0 <= row.overtime_minutes <= row.actual_work_minutes
    )


def extra_minutes(row, breaks):
    if not row.actual_check_out or not row.actual_check_in:
        return None
    if row.scheduled_check_out:
        anchor = max(row.actual_check_in, row.scheduled_check_out)
        extra = max(0, int((row.actual_check_out - anchor).total_seconds() // 60))
        for first, last in breaks:
            extra -= max(
                0, int((min(last, row.actual_check_out) - max(first, anchor)).total_seconds() // 60)
            )
        return min(row.actual_work_minutes, max(0, extra))
    if row.target_work_minutes is not None:
        return max(0, row.actual_work_minutes - row.target_work_minutes)
    return None
