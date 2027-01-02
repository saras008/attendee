"""Supervisor-witnessed attendance, including recovery after a binding ends."""
from datetime import timedelta

from sqlalchemy import select

from app.attendance.repositories import get_event_by_idempotency, get_open_record, get_record_for_workday
from app.attendance.services.approval_service import _assert_reviewer_access, reviewer_context
from app.attendance.services.attendance_engine import _WINDOW, policy_window
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.calculator import calculate, work_target_minutes
from app.attendance.services.offline_grants import authorize
from app.attendance.services.policy import decision_policy, policy_references
from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.driver.policy import entry_service
from app.models.entities import (
    AttendanceBreak, AttendanceEvent, AttendanceRecord, Employee, Office, OfflineGrant, RosterAssignment,
)
from app.permissions.context import HR_ADMIN, SUPER_ADMIN
from app.phase6.periods import require_open
from app.roster.service import ensure_handover_for_checkout


async def submit(db, ctx, payload):
    ctx = reviewer_context(ctx, emergency_submission=True)
    if payload.recovered_capture and not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN}):
        raise ForbiddenError("HR recovery required")
    now = utcnow()
    org = ctx.organization_id
    employee = await db.scalar(select(Employee).where(
        Employee.organization_id == org, Employee.id == payload.employee_id,
        Employee.deleted_at.is_(None), Employee.status == "active", Employee.employment_status != "terminated",
    ).with_for_update())
    if not employee or employee.user_id == ctx.user.id:
        raise ForbiddenError("Invalid attendance subject")
    duty = await db.scalar(select(RosterAssignment).where(
        RosterAssignment.organization_id == org, RosterAssignment.employee_id == employee.id,
        RosterAssignment.id == payload.assignment_id,
    ).with_for_update())
    if not duty:
        raise ForbiddenError("Assignment outside scope")
    await _assert_reviewer_access(db, ctx, duty)
    when = payload.event_time
    event_type = payload.event_type
    prior = await get_event_by_idempotency(db, org, employee.id, payload.idempotency_key)
    details = payload.model_dump(mode="json", exclude={"recovered_capture"})
    if payload.recovered_capture:
        from hashlib import sha256
        details["recovery_digest"] = sha256((payload.recovered_capture.signed_capture or "").encode()).hexdigest()
    details["submitted_by"] = str(ctx.user.id)
    if prior:
        if prior.source != "emergency" or prior.metadata_json.get("request") != details:
            raise ConflictError("Emergency submission changed")
        return prior.attendance_record_id
    if when > now or not duty.planned_start - timedelta(hours=2) <= when <= duty.planned_end + timedelta(hours=2):
        raise ValidationError("Event time outside assignment")
    await require_open(db, duty.office_id, duty.duty_date)
    checkout = event_type == "check_out"
    if duty.status not in ({"assigned", "checked_in"} if checkout else {"assigned"}):
        raise ConflictError("Assignment unavailable")
    if capture := payload.recovered_capture:
        if not capture.grant_id:
            raise ForbiddenError("HR recovery required")
        grant = await db.get(OfflineGrant, capture.grant_id)
        if (not grant or grant.assignment_id != duty.id or grant.consumed_at
                or capture.device_timestamp != when or capture.event_type != event_type):
            raise ConflictError("Invalid recovery evidence")
        grant, denial, _ = await authorize(db, ctx, employee, grant.binding_id, capture, now, recovery=True)
        if denial:
            raise ValidationError(denial)
        grant.consumed_at = now
    record = await get_open_record(db, org, employee.id, on_date=duty.duty_date, for_update=True)
    office = await db.get(Office, duty.office_id)
    if not office or office.organization_id != org:
        raise ForbiddenError("Invalid office")
    if checkout:
        if (not record or record.roster_assignment_id != duty.id or record.check_in_status != "accepted"
                or record.check_out_status == "pending_review" or record.actual_check_out
                or not record.actual_check_in or when <= record.actual_check_in):
            raise ConflictError("Accepted check-in required")
        await ensure_handover_for_checkout(db, ctx, attendance_record=record, office=office,
                                           override_reason=None, request=None)
    elif record or duty.attendance_record_id or await get_record_for_workday(db, org, employee.id, duty.duty_date, duty.id):
        raise ConflictError("Attendance already exists")
    policy = await decision_policy(db, employee, office, duty.duty_date, when, record=record, duty=duty)
    window = await policy_window(db, employee, office, duty.duty_date, when, duty, record, policy.values)
    if not checkout and (policy.values.get("policy_versions") or policy.values.get("driver_location")):
        policy.values["work_window"] = _WINDOW.dump_python(window, mode="json")
    breaks = []
    if checkout:
        for pause in await db.scalars(select(AttendanceBreak).where(AttendanceBreak.attendance_record_id == record.id)):
            if not pause.ended_at or pause.ended_at > when:
                raise ConflictError("Unresolved attendance break")
            breaks.append((pause.started_at, pause.ended_at))
    prior_minutes = 0
    if checkout and (policy.values.get("policy_versions") or policy.values.get("driver_work_mode") == "order"):
        completed = await db.scalars(select(AttendanceRecord).where(
            AttendanceRecord.organization_id == org, AttendanceRecord.employee_id == employee.id,
            AttendanceRecord.attendance_date == duty.duty_date, AttendanceRecord.id != record.id,
            AttendanceRecord.attendance_status != "rejected", AttendanceRecord.actual_check_out.is_not(None),
        ))
        for other in completed:
            if other.actual_check_in and other.actual_check_in < when and other.actual_check_out > record.actual_check_in:
                raise ConflictError("Overlapping shifts")
            prior_minutes += other.actual_work_minutes
    result = calculate(window, check_in=record.actual_check_in if checkout else when,
                       check_out=when if checkout else None, breaks=breaks, roster_assigned=True, prior_work_minutes=prior_minutes,
                       policy=policy.values, non_work_reason=window.non_work_reason)
    if result.attendance_status == "rejected":
        raise ConflictError("Attendance policy rejected event")
    if checkout:
        record.verification_metadata = {**record.verification_metadata, "checkout_review": {
            "before": {k: getattr(record, k) for k in ("status", "approval_status", "attendance_status")},
            "changes": {"actual_check_out": when.isoformat(), "actual_work_minutes": result.actual_work_minutes,
                        "early_departure_minutes": result.early_departure_minutes,
                        "applied_break_minutes": result.break_minutes, "applied_grace_minutes": result.applied_grace_minutes,
                        "overtime_minutes": result.overtime_minutes,
                        "target_work_minutes": work_target_minutes(window, window.non_work_reason)},
        }}
        record.check_out_status = "pending_review"
    else:
        record = AttendanceRecord(
            service_line_at_entry=entry_service(employee, duty),
            employee_id=employee.id, organization_id=org, office_id=office.id, roster_assignment_id=duty.id,
            attendance_type=event_type, occurred_at=when, attendance_date=duty.duty_date, actual_check_in=when,
            check_in_status="pending_review", source="emergency", idempotency_key=payload.idempotency_key,
            shift_id=duty.shift_id, scheduled_check_in=duty.planned_start, scheduled_check_out=duty.planned_end,
            late_minutes=result.late_minutes, policy_snapshot=policy.as_dict(),
        )
        db.add(record)
    record.verification_metadata = {**(record.verification_metadata or {}), "emergency_request": details}
    record.attendance_status, record.approval_status, record.status = "pending_review", "pending", "pending"
    await db.flush()
    db.add(AttendanceEvent(
        organization_id=org, employee_id=employee.id, attendance_record_id=record.id, event_type=event_type,
        event_timestamp=when, server_received_at=now, geofence_status="manual_review",
        source="emergency", idempotency_key=payload.idempotency_key,
        metadata_json={"request": details, "policy_snapshot": policy.as_dict(), "recovered_grant": str(capture.grant_id) if capture else None},
    ))
    await log_attendance_audit(db, organization_id=org, actor_user_id=ctx.user.id,
                               action="attendance.emergency_submitted", decision="info",
                               employee_id=employee.id, attendance_record_id=record.id,
                               metadata={"event_type": event_type, "recovery": bool(capture), **policy_references(policy.values)})
    return record.id


async def current_assignments(db, ctx):
    """Return the minimum information needed to witness a current shift."""
    ctx = reviewer_context(ctx, emergency_submission=True)
    now = utcnow()
    query = select(RosterAssignment, Employee.full_name, Employee.employee_number, Office.name).join(
        Employee, Employee.id == RosterAssignment.employee_id
    ).join(Office, Office.id == RosterAssignment.office_id).where(
        RosterAssignment.organization_id == ctx.organization_id,
        Office.organization_id == ctx.organization_id, Employee.organization_id == ctx.organization_id,
        Employee.deleted_at.is_(None), Employee.status == "active", Employee.employment_status != "terminated",
        Employee.user_id.is_distinct_from(ctx.user.id),
        RosterAssignment.planned_start <= now + timedelta(hours=2),
        RosterAssignment.planned_end >= now - timedelta(hours=2),
        RosterAssignment.status.in_(("assigned", "checked_in")),
    )
    if not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN}):
        query = query.where(Employee.manager_id == ctx.employee_id,
                            Office.id.in_(ctx.office_ids or ctx.employee_office_ids))
    rows = await db.execute(query.order_by(Employee.full_name, RosterAssignment.planned_start))
    return [dict(id=duty.id, employee_id=duty.employee_id, employee_name=name, employee_number=number,
                 office=office, starts_at=duty.planned_start, ends_at=duty.planned_end)
            for duty, name, number, office in rows]
