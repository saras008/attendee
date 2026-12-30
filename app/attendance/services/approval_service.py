from datetime import datetime
from uuid import UUID

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.attendance.repositories import can_read_all, get_record
from app.attendance.services.audit import log_attendance_audit
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendanceApproval, AttendanceCorrectionRequest, AttendanceEvent, AttendanceException, AttendanceRecord, Employee,
)
from app.roster.service import sync_roster_attendance
from app.permissions.context import (
    HR_ADMIN, KORLAP, OFFICE_ADMIN, SQUAD_LEADER, SUPER_ADMIN, SUPERVISOR, TenantContext,
)
from app.repositories.base import paginate
from app.repositories.tenant import employee_office_ids

ALLOWED_CORRECTION_FIELDS = {
    "actual_check_in", "actual_check_out", "late_minutes", "early_departure_minutes",
    "actual_work_minutes", "overtime_minutes", "attendance_status",
}
ALLOWED_CORRECTION_STATUSES = {"present", "late", "pending_review"}


def _approval_level(ctx: TenantContext) -> str:
    if HR_ADMIN in ctx.roles or SUPER_ADMIN in ctx.roles:
        return "hr_admin"
    if OFFICE_ADMIN in ctx.roles:
        return "office_admin"
    if SUPERVISOR in ctx.roles:
        return "supervisor"
    if SQUAD_LEADER in ctx.roles:
        return "squad_leader"
    if KORLAP in ctx.roles:
        return "korlap"
    raise ForbiddenError("Approval permission required")


async def _assert_reviewer_access(db: AsyncSession, ctx: TenantContext, record: AttendanceRecord) -> None:
    ctx.assert_read_only()
    ctx.assert_org_access(record.organization_id)
    if record.employee_id == ctx.employee_id:
        raise ForbiddenError("You cannot approve your own attendance")
    employee = await db.get(Employee, record.employee_id)
    if employee is None or employee.organization_id != ctx.organization_id:
        raise ForbiddenError("Cross-organization attendance approval is not allowed")
    office_ids = await employee_office_ids(db, record.employee_id)
    if not ctx.can_access_employee(
        record.organization_id, record.employee_id, employee.manager_id, office_ids
    ):
        raise ForbiddenError("Attendance is outside your approval scope")
    level = _approval_level(ctx)
    if level in {"office_admin", "squad_leader", "korlap"} and record.office_id not in (ctx.office_ids or ctx.employee_office_ids):
        raise ForbiddenError("Attendance office is outside your approval scope")
    if level == "supervisor" and (employee.manager_id != ctx.employee_id or
            not ctx.can_access_office(record.organization_id, record.office_id)):
        raise ForbiddenError("Supervisor approval is limited to direct reports at accessible sites")


async def review_record(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    record_id: UUID,
    approve: bool,
    comments: str | None = None,
    now: datetime | None = None,
) -> AttendanceRecord:
    server_now = now or utcnow()
    record = await get_record(db, ctx, record_id, for_update=True)
    await _assert_reviewer_access(db, ctx, record)
    rules = record.policy_snapshot or {}
    if rules.get("policy_versions"):
        level = _approval_level(ctx)
        if rules.get("require_hr_approval") and level != "hr_admin":
            raise ForbiddenError("HR approval required")
        if rules.get("require_supervisor_approval") and level not in {"hr_admin", "supervisor"}:
            raise ForbiddenError("Supervisor approval required")
    if record.approval_status != "pending" and record.attendance_status != "pending_review":
        raise ConflictError("Absensi ini tidak sedang menunggu review.")
    comments = comments.strip() if comments else None
    if not approve and not comments:
        raise ValidationError("Alasan penolakan wajib diisi.")
    decision = "approved" if approve else "rejected"
    checkout_pending = record.check_out_status == "pending_review"
    approval = AttendanceApproval(
        organization_id=ctx.organization_id,
        attendance_record_id=record.id,
        approver_user_id=ctx.user.id,
        approval_level=_approval_level(ctx),
        decision=decision,
        comments=comments,
        created_at=server_now,
    )
    db.add(approval)
    record.approval_status = decision
    if checkout_pending:
        metadata = dict(record.verification_metadata or {})
        proposed = metadata.pop("checkout_review", {})
        record.verification_metadata = metadata
        if approve:
            for field, value in proposed.get("changes", {}).items():
                setattr(record, field, datetime.fromisoformat(value) if field == "actual_check_out" else value)
            record.check_out_status = "accepted"
            record.attendance_status = "late" if record.late_minutes > 0 else "present"
            record.status = "completed"
        else:
            prior = proposed.get("before", {})
            record.status = prior.get("status", "active")
            record.attendance_status = prior.get("attendance_status", "late" if record.late_minutes > 0 else "present")
            record.approval_status = prior.get("approval_status", "not_required")
            record.actual_check_out = None
            record.check_out_status = "rejected"
            if not proposed:
                record.actual_work_minutes = record.early_departure_minutes = record.overtime_minutes = 0
                record.applied_break_minutes = record.applied_grace_minutes = None
    elif approve:
        if record.attendance_status == "pending_review":
            record.attendance_status = "late" if record.late_minutes > 0 else "present"
        record.check_in_status = "accepted"
        record.status = "active"
    else:
        record.status = "rejected"
        record.attendance_status = "rejected"
        record.check_in_status = "rejected"
    event = await db.scalar(select(AttendanceEvent).where(
        AttendanceEvent.attendance_record_id == record.id,
        AttendanceEvent.event_type == ("check_out" if checkout_pending else "check_in"),
    ).order_by(AttendanceEvent.event_timestamp.desc(), AttendanceEvent.created_at.desc()).limit(1))
    if event:
        event.metadata_json = {**(event.metadata_json or {}), "review_decision": decision}
        await db.execute(update(AttendanceException).where(
            AttendanceException.attendance_event_id == event.id,
            AttendanceException.organization_id == record.organization_id,
            AttendanceException.status == "open",
        ).values(status="resolved", resolved_by=ctx.user.id, resolved_at=server_now))
    if approve and record.actual_check_in is not None:
        await sync_roster_attendance(db, record, checked_out=record.actual_check_out is not None)
    await db.flush()
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.reviewed",
        decision="success" if approve else "failure", actor_user_id=ctx.user.id,
        employee_id=record.employee_id, attendance_record_id=record.id,
        after={"approval_status": decision, "level": approval.approval_level,
               "event_type": "check_out" if checkout_pending else "check_in",
               "approval_id": str(approval.id)},
    )
    return record


async def create_correction(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    attendance_id: UUID,
    reason: str,
    requested_change: dict,
    now: datetime | None = None,
) -> AttendanceCorrectionRequest:
    employee = await require_self_employee(db, ctx)
    record = await get_record(db, ctx, attendance_id)
    if record.employee_id != employee.id:
        raise ConflictError("Correction requests are limited to your own attendance")
    unknown = set(requested_change) - ALLOWED_CORRECTION_FIELDS
    if unknown:
        raise ValidationError(f"Unsupported correction fields: {', '.join(sorted(unknown))}")
    if "attendance_status" in requested_change and requested_change["attendance_status"] not in ALLOWED_CORRECTION_STATUSES:
        raise ValidationError("Invalid corrected attendance status")
    before = {
        field: getattr(record, field).isoformat() if isinstance(getattr(record, field), datetime)
        else getattr(record, field)
        for field in ALLOWED_CORRECTION_FIELDS
    }
    item = AttendanceCorrectionRequest(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        requested_change=requested_change,
        before_snapshot=before,
        reason=reason,
        approval_status="pending",
        created_at=now or utcnow(),
    )
    db.add(item)
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.correction_requested",
        decision="review", actor_user_id=ctx.user.id, employee_id=employee.id,
        attendance_record_id=record.id, after={"fields": sorted(requested_change)},
    )
    await db.flush()
    return item


async def list_corrections(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    own_only: bool = False,
    approval_status: str | None = None,
) -> tuple[list[AttendanceCorrectionRequest], int]:
    stmt = select(AttendanceCorrectionRequest).where(
        AttendanceCorrectionRequest.organization_id == ctx.organization_id
    )
    if own_only:
        employee = await require_self_employee(db, ctx)
        stmt = stmt.where(AttendanceCorrectionRequest.employee_id == employee.id)
    elif not can_read_all(ctx):
        from app.phase6.services import scoped_employee_ids
        scope = scoped_employee_ids(ctx)
        if scope is not None:
            stmt = stmt.where(AttendanceCorrectionRequest.employee_id.in_(scope))
        else:
            employee = await require_self_employee(db, ctx)
            stmt = stmt.where(AttendanceCorrectionRequest.employee_id == employee.id)
    if approval_status:
        stmt = stmt.where(AttendanceCorrectionRequest.approval_status == approval_status)
    stmt = stmt.order_by(AttendanceCorrectionRequest.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def review_correction(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    correction_id: UUID,
    approve: bool,
    comments: str | None = None,
    now: datetime | None = None,
) -> AttendanceCorrectionRequest:
    server_now = now or utcnow()
    item = await db.scalar(
        select(AttendanceCorrectionRequest).where(
            AttendanceCorrectionRequest.id == correction_id,
            AttendanceCorrectionRequest.organization_id == ctx.organization_id,
        )
    )
    if item is None:
        raise NotFoundError("Correction request not found")
    record = await get_record(db, ctx, item.attendance_record_id, for_update=True)
    await _assert_reviewer_access(db, ctx, record)
    if item.approval_status != "pending":
        raise ConflictError("Correction request has already been reviewed")
    item.reviewed_by = ctx.user.id
    item.reviewed_at = server_now
    before = dict(item.before_snapshot)
    after: dict = {}
    if approve:
        from app.phase6.periods import require_open
        await require_open(db, record.office_id, record.attendance_date)
        for field, value in item.requested_change.items():
            if field in {"actual_check_in", "actual_check_out"} and isinstance(value, str):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            setattr(record, field, value)
            after[field] = value.isoformat() if isinstance(value, datetime) else value
        record.attendance_status = item.requested_change.get("attendance_status", "corrected")
        record.status = "corrected"
        record.approval_status = "approved"
        item.approval_status = "approved"
    else:
        item.approval_status = "rejected"
        item.rejection_reason = comments or "Correction rejected"
    approval = AttendanceApproval(
        organization_id=ctx.organization_id,
        attendance_record_id=record.id,
        approver_user_id=ctx.user.id,
        approval_level=_approval_level(ctx),
        decision="approved" if approve else "rejected",
        comments=comments,
        created_at=server_now,
    )
    db.add(approval)
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.correction_reviewed",
        decision="success" if approve else "failure", actor_user_id=ctx.user.id,
        employee_id=item.employee_id, attendance_record_id=record.id,
        before={"correction_id": str(item.id), "snapshot": before},
        after={"approval_status": item.approval_status, "changes": after},
    )
    await db.flush()
    return item


async def pending_approvals(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int
) -> tuple[list[AttendanceRecord], int]:
    ctx.assert_read_only()
    stmt = (
        select(AttendanceRecord)
        .options(selectinload(AttendanceRecord.employee))
        .where(
            AttendanceRecord.organization_id == ctx.organization_id,
            or_(
                AttendanceRecord.approval_status == "pending",
                AttendanceRecord.attendance_status == "pending_review",
            ),
        )
    )
    if not can_read_all(ctx):
        from app.phase6.services import scoped_employee_ids
        scope = scoped_employee_ids(ctx)
        if SUPERVISOR in ctx.roles and ctx.employee_id and scope is None:
            stmt = stmt.where(AttendanceRecord.employee_id.in_(
                select(Employee.id).where(Employee.manager_id == ctx.employee_id)
            ))
        elif scope is not None:
            stmt = stmt.where(AttendanceRecord.employee_id.in_(scope))
        else:
            raise ForbiddenError("Approval permission required")
    level = _approval_level(ctx)
    if level == "supervisor":
        stmt = stmt.where(
            AttendanceRecord.employee_id.in_(select(Employee.id).where(Employee.manager_id == ctx.employee_id)),
            AttendanceRecord.office_id.in_(ctx.office_ids or ctx.employee_office_ids),
        )
    elif level in {"office_admin", "squad_leader", "korlap"}:
        stmt = stmt.where(AttendanceRecord.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
    stmt = stmt.order_by(AttendanceRecord.attendance_date.desc())
    return await paginate(db, stmt, page, page_size)
