import hashlib
import json
from dataclasses import replace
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


def local_context(ctx: TenantContext) -> TenantContext:
    """Only platform admins can carry authority across organization boundaries."""
    grants = [
        grant for grant in ctx.grants
        if grant.name == SUPER_ADMIN or (
            grant.organization_id == ctx.organization_id
            and not (grant.name == HR_ADMIN and grant.office_id is not None)
        )
    ]
    return replace(ctx, grants=grants, roles={grant.name for grant in grants})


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


def reviewer_context(ctx: TenantContext, *, emergency_submission: bool = False) -> TenantContext:
    ctx = local_context(ctx)
    ctx.assert_read_only()
    if emergency_submission and not ctx.roles.intersection({SUPER_ADMIN, HR_ADMIN, SUPERVISOR}):
        raise ForbiddenError("Emergency attendance permission required")
    if ctx.is_super_admin or HR_ADMIN in ctx.roles:
        return ctx
    level = SUPERVISOR if emergency_submission else _approval_level(ctx)
    # Never combine one role's authority with another role's office grants.
    grants = [grant for grant in ctx.grants if grant.name == level]
    sites = {grant.office_id for grant in grants if grant.office_id is not None}
    if level == SUPERVISOR and not ctx.employee_id:
        raise ForbiddenError("Supervisor profile required")
    return replace(ctx, grants=grants, roles={level}, employee_office_ids=sites or ctx.employee_office_ids)


async def _assert_reviewer_access(db: AsyncSession, ctx: TenantContext, record: AttendanceRecord) -> None:
    ctx = reviewer_context(ctx)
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


def review_version(record, correction=None):
    state = [record.id, record.employee_id, record.office_id, record.roster_assignment_id,
             record.attendance_date, record.actual_check_in, record.actual_check_out,
             record.check_in_status, record.check_out_status, record.attendance_status,
             record.approval_status, record.verification_metadata, record.policy_snapshot]
    if correction:
        state.extend([correction.id, correction.approval_status, correction.requested_change])
    return hashlib.sha256(json.dumps(state, sort_keys=True, default=str).encode()).hexdigest()


def high_risk(record, codes):
    # Approval requirements are independent of dashboard pattern grouping.
    restricted = {"failed_face_verification", "failed_liveness", "invalid_gps_evidence",
                  "mock_location", "mock_location_signal", "device_clock_inconsistency",
                  "identity_conflict", "evidence_conflict", "suspected_manipulation"}
    metadata = record.verification_metadata or {}
    return (not restricted.isdisjoint(codes)
            or any(metadata.get(key) in {"rejected", "review_required", "failed"} for key in (
                "biometric_status", "liveness_status", "check_out_biometric_status", "check_out_liveness_status")))


async def review_codes(db, records):
    """Include signals observed before the device successfully submitted a record."""
    from sqlalchemy import String, and_, cast, func

    if not records:
        return {}
    case, row = AttendanceException, AttendanceRecord
    duty = func.coalesce(cast(row.roster_assignment_id, String), cast(row.attendance_date, String))
    observed = and_(
        case.attendance_record_id.is_(None),
        case.code == "mock_location_signal",
        case.status == "open",
        case.details["office_id"].as_string() == cast(row.office_id, String),
        case.details["duty"].as_string() == duty,
    )
    stmt = select(row.id, case.code).join(case, and_(
        case.organization_id == row.organization_id,
        case.employee_id == row.employee_id,
        or_(case.attendance_record_id == row.id, observed),
    )).where(row.id.in_([record.id for record in records]))
    codes = {record.id: set() for record in records}
    for key, code in await db.execute(stmt):
        codes[key].add(code)
    return codes


async def exception_codes(db, record):
    return (await review_codes(db, [record]))[record.id]


def review_permissions(ctx, record, codes=(), *, manual_proof=False):
    ctx = reviewer_context(ctx)
    emergency = (record.verification_metadata or {}).get("emergency_request") or {}
    rules = record.policy_snapshot or {}
    hr = bool(high_risk(record, codes) or manual_proof or emergency.get("recovery_digest")
              or (record.verification_metadata or {}).get("late_sync_case")
              or (rules.get("policy_versions") and rules.get("require_hr_approval")))
    level = _approval_level(ctx)
    allowed = (record.employee_id != ctx.employee_id and emergency.get("submitted_by") != str(ctx.user.id)
               and (not hr or level == "hr_admin")
               and (not rules.get("policy_versions") or not rules.get("require_supervisor_approval")
                    or level in {"supervisor", "hr_admin"}))
    return hr, allowed


async def review_record(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    record_id: UUID,
    approve: bool,
    expected_version: str | None = None,
    comments: str | None = None,
    now: datetime | None = None,
) -> AttendanceRecord:
    ctx = reviewer_context(ctx)
    server_now = now or utcnow()
    record = await get_record(db, ctx, record_id, for_update=True)
    await _assert_reviewer_access(db, ctx, record)
    if expected_version is not None and review_version(record) != expected_version:
        raise ConflictError("Catatan berubah. Muat ulang sebelum memutuskan.")
    if not review_permissions(ctx, record, await exception_codes(db, record))[1]:
        raise ForbiddenError("Keputusan memerlukan peninjau independen yang berwenang.")
    emergency = (record.verification_metadata or {}).get("emergency_request")
    if emergency and (record.verification_metadata or {}).get("late_sync_case") and not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN}):
        raise ForbiddenError("Validasi luring terlambat wajib ditinjau HR independen.")
    if emergency and emergency["submitted_by"] == str(ctx.user.id):
        raise ForbiddenError("Emergency attendance requires independent review")
    if emergency:
        from app.models.entities import PhotoReview
        investigation = await db.scalar(select(PhotoReview).where(
            PhotoReview.organization_id == record.organization_id,
            PhotoReview.employee_id == record.employee_id,
            PhotoReview.record_id == record.id,
            PhotoReview.proof_id == emergency["idempotency_key"],
            PhotoReview.status == "hr",
        ))
        if investigation:
            if not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN}):
                raise ForbiddenError("HR approval required for manual proof")
            investigation.status = "approved" if approve else "rejected"
            investigation.note = (comments or "")[:500]
        from app.phase6.periods import require_open
        if approve:
            await require_open(db, record.office_id, record.attendance_date)
        from app.models.entities import RosterAssignment
        assignment = await db.get(RosterAssignment, record.roster_assignment_id, with_for_update=True)
        if approve and (not assignment or assignment.employee_id != record.employee_id
                        or assignment.organization_id != ctx.organization_id
                        or assignment.office_id != record.office_id or assignment.status not in {"assigned", "checked_in"}):
            raise ConflictError("Assignment changed during review")
        record.verification_metadata = {k: v for k, v in record.verification_metadata.items()
                                        if k != "emergency_request"}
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
    if (record.verification_metadata or {}).get("review_clarification"):
        record.verification_metadata = {k: v for k, v in record.verification_metadata.items()
                                        if k != "review_clarification"}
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
        AttendanceEvent.idempotency_key == emergency["idempotency_key"] if emergency else True,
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
    evidence: str | None = None,
    now: datetime | None = None,
) -> AttendanceCorrectionRequest:
    employee = await require_self_employee(db, ctx)
    record = await get_record(db, ctx, attendance_id, for_update=True)
    if record.employee_id != employee.id:
        raise ConflictError("Correction requests are limited to your own attendance")
    if "actual_check_out" in requested_change:
        from app.attendance.services.attendance_engine import checkout_deadline
        server_now = now or utcnow()
        if not reason.strip() or not evidence or not evidence.strip():
            raise ValidationError("Alasan dan referensi bukti wajib diisi.")
        if (not record.actual_check_in or record.actual_check_out or record.check_out_status == "pending_review" or
                record.attendance_status in {"cancelled", "rejected", "pending_review"} or
                server_now <= checkout_deadline(record)):
            raise ConflictError("Catatan belum dapat dikoreksi.")
        proposed = datetime.fromisoformat(requested_change["actual_check_out"])
        if not record.actual_check_in < proposed <= server_now:
            raise ValidationError("Jam pulang harus setelah masuk dan tidak di masa depan.")
        pending = await db.scalar(select(AttendanceCorrectionRequest.id).where(
            AttendanceCorrectionRequest.organization_id == ctx.organization_id,
            AttendanceCorrectionRequest.attendance_record_id == record.id,
            AttendanceCorrectionRequest.approval_status == "pending",
        ).limit(1))
        if pending:
            raise ConflictError("Koreksi masih menunggu tinjauan.")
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
        requested_change={**requested_change, "evidence": evidence} if evidence else requested_change,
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


async def pending_checkout_corrections(db, ctx, record_id):
    record = await get_record(db, ctx, record_id)
    await _assert_reviewer_access(db, ctx, record)
    rows = await db.scalars(select(AttendanceCorrectionRequest).where(
        AttendanceCorrectionRequest.organization_id == ctx.organization_id,
        AttendanceCorrectionRequest.attendance_record_id == record.id,
        AttendanceCorrectionRequest.approval_status == "pending",
    ))
    return [{"id": row.id, "reason": row.reason, "evidence": row.requested_change["evidence"],
             "actual_check_out": row.requested_change["actual_check_out"]}
            for row in rows if not row.before_snapshot.get("submitted_by")
            and set(row.requested_change) == {"evidence", "actual_check_out"}]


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
    checkout_only: bool = False,
    clarify: bool = False,
    expected_version: str | None = None,
) -> AttendanceCorrectionRequest:
    ctx = reviewer_context(ctx)
    server_now = now or utcnow()
    item = await db.scalar(
        select(AttendanceCorrectionRequest).where(
            AttendanceCorrectionRequest.id == correction_id,
            AttendanceCorrectionRequest.organization_id == ctx.organization_id,
        ).with_for_update().execution_options(populate_existing=True)
    )
    if item is None or (checkout_only and (
        item.before_snapshot.get("submitted_by") or not item.requested_change.get("evidence")
        or set(item.requested_change) != {"actual_check_out", "evidence"}
    )):
        raise NotFoundError("Correction request not found")
    record = await get_record(db, ctx, item.attendance_record_id, for_update=True)
    await _assert_reviewer_access(db, ctx, record)
    if approve and (record.verification_metadata or {}).get("emergency_request"):
        raise ConflictError("Resolve the emergency attendance review first")
    if item.approval_status != "pending":
        raise ConflictError("Correction request has already been reviewed")
    from app.attendance.services import time_corrections as revisions
    if item.employee_id != record.employee_id:
        raise ConflictError("Personel tidak sesuai dengan catatan.")
    if expected_version is not None and expected_version != review_version(record, item):
        raise ConflictError("Koreksi berubah. Muat ulang sebelum memutuskan.")
    own, _, allowed = revisions.permissions(ctx, item, record, await exception_codes(db, record))
    if own or (not clarify and not allowed):
        raise ForbiddenError("Koreksi memerlukan peninjau independen yang berwenang.")
    comments = (comments or "").strip() or None
    if not approve and not comments:
        raise ValidationError("Sertakan alasan keputusan.")
    if clarify:
        await revisions.clarification(db, ctx, record, comments, item)
        item.requested_change = {**item.requested_change, "clarification": comments}
        await db.flush()
        return item
    item.reviewed_by = ctx.user.id
    item.reviewed_at = server_now
    before = dict(item.before_snapshot)
    after: dict = {}
    if approve:
        from app.phase6.periods import require_open
        await require_open(db, record.office_id, record.attendance_date)
        if before.get("submitted_by"):
            impact = await revisions.apply_revision(db, ctx, record, item, server_now)
            item.requested_change = {**item.requested_change, "impact": impact}
            after.update(impact)
        else:
            if "actual_check_out" in item.requested_change and (
                record.actual_check_out or not record.actual_check_in or record.check_out_status == "pending_review" or
                record.actual_check_in.isoformat() != before.get("actual_check_in") or
                record.attendance_status in {"cancelled", "rejected", "pending_review"}
            ):
                raise ConflictError("Catatan berubah. Periksa kembali sebelum menyetujui.")
            if "actual_check_out" in item.requested_change:
                from app.attendance.services import attendance_engine as engine
                from app.models.entities import Office, RosterAssignment
                from app.roster.service import ensure_handover_for_checkout
                await engine.require_closed_break(db, record)
                office = await db.get(Office, record.office_id)
                await ensure_handover_for_checkout(db, ctx, attendance_record=record, office=office)
                rules = dict(record.policy_snapshot or {})
                duty = await db.get(RosterAssignment, record.roster_assignment_id) if record.roster_assignment_id else None
                window = await engine.policy_window(db, record.employee, office, record.attendance_date,
                                                    server_now, duty, record, rules)
                proposed = datetime.fromisoformat(item.requested_change["actual_check_out"])
                overlap = await db.scalar(select(AttendanceRecord.id).where(
                    AttendanceRecord.organization_id == record.organization_id,
                    AttendanceRecord.employee_id == record.employee_id,
                    AttendanceRecord.id != record.id,
                    AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
                    AttendanceRecord.actual_check_in > record.actual_check_in,
                    AttendanceRecord.actual_check_in < proposed,
                ).limit(1))
                if overlap:
                    raise ConflictError("Jam pulang melewati jam masuk penugasan berikutnya.")
                calc = await engine.checkout_calculation(db, record, window, proposed, rules, rules.get("non_work_reason"))
                record.actual_work_minutes = calc.actual_work_minutes
                record.applied_break_minutes = calc.break_minutes
                record.early_departure_minutes = calc.early_departure_minutes
                record.overtime_minutes = calc.overtime_minutes
                record.check_out_status = "accepted"
        for field, value in item.requested_change.items():
            if field not in ALLOWED_CORRECTION_FIELDS:
                continue
            if field in {"actual_check_in", "actual_check_out"} and isinstance(value, str):
                value = datetime.fromisoformat(value.replace("Z", "+00:00"))
            setattr(record, field, value)
            after[field] = value.isoformat() if isinstance(value, datetime) else value
        record.attendance_status = item.requested_change.get("attendance_status", "corrected")
        record.status = "corrected"
        record.approval_status = "approved"
        if record.actual_check_out and (record.roster_assignment_id or not before.get("submitted_by")):
            await sync_roster_attendance(db, record, checked_out=True)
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
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int, record_id: UUID | None = None
) -> tuple[list[AttendanceRecord], int]:
    ctx = reviewer_context(ctx)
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
    if record_id:
        stmt = stmt.where(AttendanceRecord.id == record_id)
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
    stmt = stmt.order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.id.desc())
    return await paginate(db, stmt, page, page_size)
