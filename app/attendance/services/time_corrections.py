"""Time corrections retain the observed timestamps and each reviewed revision."""

from datetime import UTC

from sqlalchemy import func, select

from app.attendance.repositories import get_record
from app.attendance.services import approval_service as approvals
from app.attendance.services.attendance_engine import checkout_deadline
from app.attendance.services.audit import log_attendance_audit
from app.biometrics.services._common import utcnow
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import AttendanceCorrectionRequest as Correction
from app.models.entities import AttendanceRecord as Record
from app.models.entities import Employee, Office, PolicyNotice
from app.permissions.context import HR_ADMIN, SUPER_ADMIN, SUPERVISOR
from app.phase6.periods import require_open
from app.repositories.base import pages


def reviewer(ctx):
    ctx = approvals.reviewer_context(ctx)
    if not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN, SUPERVISOR}):
        raise ForbiddenError("Koreksi waktu memerlukan supervisor atau HR.")
    return ctx


def permissions(ctx, item, record, codes=()):
    author = item.before_snapshot.get("submitted_by")
    own = author == str(ctx.user.id)
    hr = bool(
        approvals.high_risk(record, codes)
        or "actual_check_in" in item.requested_change
        or item.before_snapshot.get("actual_check_out")
        or (record.policy_snapshot or {}).get("require_hr_approval")
    )
    allowed = not own and (not hr or bool(ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN})))
    return own, hr, allowed


async def queue(db, ctx, record_id, page=None, page_size=None):
    ctx = reviewer(ctx)
    org = ctx.organization_id
    stmt = (
        select(Correction, Record, Employee.full_name, Office.timezone)
        .join(Record, Record.id == Correction.attendance_record_id)
        .join(Employee, Employee.id == Record.employee_id)
        .join(Office, Office.id == Record.office_id)
        .where(
            Correction.organization_id == org,
            Record.organization_id == org,
            Employee.organization_id == org,
            Office.organization_id == org,
            Correction.employee_id == Record.employee_id,
            Employee.id != ctx.employee_id,
            Employee.deleted_at.is_(None),
        )
    )
    if SUPERVISOR in ctx.roles and not ctx.roles.intersection({HR_ADMIN, SUPER_ADMIN}):
        stmt = stmt.where(
            Employee.manager_id == ctx.employee_id,
            Record.office_id.in_(ctx.office_ids or ctx.employee_office_ids),
        )
    if record_id:
        stmt = stmt.where(Record.id == record_id)
    stmt = stmt.order_by(Correction.created_at.desc(), Correction.id.desc())
    if page:
        stmt = stmt.where(Correction.approval_status == "pending")
        total = await db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
        stmt = stmt.limit(page_size).offset((page - 1) * page_size)
    items = []
    rows = (await db.execute(stmt)).all()
    codes = await approvals.review_codes(db, [row[1] for row in rows])
    for item, record, name, zone in rows:
        own, hr, allowed = permissions(ctx, item, record, codes.get(record.id, []))
        before, change = item.before_snapshot, item.requested_change
        items.append(
            {
                "id": item.id,
                "attendance_record_id": record.id,
                "employee_name": name,
                "attendance_date": before.get("attendance_date", record.attendance_date),
                "office_timezone": zone,
                "roster_assignment_id": before.get(
                    "roster_assignment_id", record.roster_assignment_id
                ),
                "original_check_in": before.get("actual_check_in"),
                "original_check_out": before.get("actual_check_out"),
                "actual_check_in": change.get("actual_check_in", before.get("actual_check_in")),
                "actual_check_out": change.get("actual_check_out", before.get("actual_check_out")),
                "reason": item.reason,
                "evidence": change.get("evidence"),
                "submitted_by_me": own,
                "requires_hr": hr,
                "can_decide": allowed and item.approval_status == "pending",
                "clarification": change.get("clarification"),
                "review_version": approvals.review_version(record, item),
                "status": item.approval_status,
                "reviewed_at": item.reviewed_at,
                "created_at": item.created_at,
                "rejection_reason": item.rejection_reason,
                "impact": change.get("impact"),
            }
        )
    if not page:
        return items
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages(total, page_size),
    }


async def propose(db, ctx, record_id, payload):
    ctx = reviewer(ctx)
    record = await get_record(db, ctx, record_id, for_update=True)
    await approvals._assert_reviewer_access(db, ctx, record)
    if (
        payload.review_version != approvals.review_version(record)
        or record.actual_check_in != payload.original_check_in
        or record.actual_check_out != payload.original_check_out
    ):
        raise ConflictError("Catatan berubah. Muat ulang sebelum mengajukan.")
    if (
        not record.attendance_date
        or record.assignment_review_required
        or record.attendance_status not in {"present", "late", "corrected"}
        or record.approval_status == "pending"
        or record.check_out_status == "pending_review"
    ):
        raise ConflictError("Selesaikan peninjauan catatan terlebih dahulu.")
    await require_open(db, record.office_id, record.attendance_date)
    now = utcnow()
    if not record.actual_check_out and now <= checkout_deadline(record):
        raise ConflictError("Batas absen pulang belum terlewati.")
    start = payload.actual_check_in or record.actual_check_in
    end = payload.actual_check_out or record.actual_check_out
    if not end or not start < end <= now:
        raise ValidationError("Jam pulang harus setelah masuk dan tidak di masa depan.")
    change = {
        field: value.astimezone(UTC).isoformat()
        for field, value in (("actual_check_in", start), ("actual_check_out", end))
        if value != getattr(record, field)
    }
    if not change:
        raise ValidationError("Masukkan perubahan waktu.")
    if await db.scalar(
        select(Correction.id).where(
            Correction.organization_id == ctx.organization_id,
            Correction.attendance_record_id == record.id,
            Correction.approval_status == "pending",
        )
    ):
        raise ConflictError("Koreksi masih menunggu tinjauan.")
    before = {key: getattr(record, key) for key in approvals.ALLOWED_CORRECTION_FIELDS}
    before.update(
        actual_check_in=record.actual_check_in.isoformat(),
        actual_check_out=record.actual_check_out.isoformat() if record.actual_check_out else None,
        submitted_by=str(ctx.user.id),
        review_version=payload.review_version,
        attendance_date=record.attendance_date.isoformat(),
        roster_assignment_id=str(record.roster_assignment_id)
        if record.roster_assignment_id
        else None,
    )
    item = Correction(
        organization_id=ctx.organization_id,
        employee_id=record.employee_id,
        attendance_record_id=record.id,
        requested_change={**change, "evidence": payload.evidence},
        before_snapshot=before,
        reason=payload.reason,
        approval_status="pending",
        created_at=now,
    )
    db.add(item)
    await db.flush()
    await log_attendance_audit(
        db,
        organization_id=ctx.organization_id,
        action="attendance.correction_requested",
        decision="review",
        actor_user_id=ctx.user.id,
        employee_id=record.employee_id,
        attendance_record_id=record.id,
        after={"fields": sorted(change), "correction_id": str(item.id)},
    )
    return item


async def clarification(db, ctx, record, comments, item=None):
    from uuid import uuid4

    recipient = (
        item.before_snapshot.get("submitted_by")
        if item
        else (record.verification_metadata or {}).get("emergency_request", {}).get("submitted_by")
    )
    recipient = recipient or record.employee.user_id
    if not recipient or str(recipient) == str(ctx.user.id):
        raise ConflictError("Pengaju tidak dapat menerima permintaan kelengkapan.")
    from app.models.entities import User

    user_id = await db.scalar(
        select(User.id).where(
            User.id == recipient, User.organization_id == ctx.organization_id, User.is_active
        )
    )
    if not user_id:
        raise ConflictError("Akun pengaju tidak aktif.")
    db.add(
        PolicyNotice(
            organization_id=ctx.organization_id,
            user_id=user_id,
            event=f"clarification:{uuid4()}",
            message=f"Lengkapi bukti absensi {record.attendance_date}. {comments}",
            email_pending=False,
            push_pending=False,
        )
    )
    await log_attendance_audit(
        db,
        organization_id=ctx.organization_id,
        action="attendance.clarification_requested",
        decision="review",
        actor_user_id=ctx.user.id,
        employee_id=record.employee_id,
        attendance_record_id=record.id,
        after={"comments": comments, "correction_id": str(item.id) if item else None},
    )


async def clarify_record(db, ctx, record_id, payload):
    ctx = approvals.reviewer_context(ctx)
    record = await get_record(db, ctx, record_id, for_update=True)
    await approvals._assert_reviewer_access(db, ctx, record)
    if payload.review_version != approvals.review_version(record) or (
        record.approval_status != "pending" and record.attendance_status != "pending_review"
    ):
        raise ConflictError("Catatan berubah. Muat ulang sebelum meninjau.")
    await clarification(db, ctx, record, payload.comments)
    record.verification_metadata = {
        **(record.verification_metadata or {}),
        "review_clarification": payload.comments,
    }


async def apply_revision(db, ctx, record, item, now):
    from datetime import datetime

    from app.attendance.services import attendance_engine as engine
    from app.models.entities import AttendanceBreak, RosterAssignment
    from app.roster.service import ensure_handover_for_checkout

    before = item.before_snapshot
    if before.get("review_version") != approvals.review_version(record):
        raise ConflictError("Catatan berubah sejak pengajuan. Periksa kembali.")
    change = item.requested_change
    start = datetime.fromisoformat(change.get("actual_check_in", before["actual_check_in"]))
    end = datetime.fromisoformat(change.get("actual_check_out", before["actual_check_out"]))
    if not start < end <= now:
        raise ValidationError("Rentang waktu tidak sah.")
    await engine.require_closed_break(db, record)
    office = await db.scalar(
        select(Office).where(
            Office.organization_id == ctx.organization_id, Office.id == record.office_id
        )
    )
    if not office:
        raise ConflictError("Lokasi tidak tersedia.")
    duty = None
    if record.roster_assignment_id:
        duty = await db.scalar(
            select(RosterAssignment)
            .where(
                RosterAssignment.organization_id == ctx.organization_id,
                RosterAssignment.employee_id == record.employee_id,
                RosterAssignment.office_id == record.office_id,
                RosterAssignment.id == record.roster_assignment_id,
                RosterAssignment.duty_date == record.attendance_date,
            )
            .with_for_update()
        )
        if not duty or duty.attendance_record_id not in {None, record.id}:
            raise ConflictError("Penugasan berubah.")
    if not record.actual_check_out:
        await ensure_handover_for_checkout(db, ctx, attendance_record=record, office=office)
    if await db.scalar(
        select(AttendanceBreak.id).where(
            AttendanceBreak.organization_id == ctx.organization_id,
            AttendanceBreak.attendance_record_id == record.id,
            AttendanceBreak.status.in_(("open", "closed")),
            (AttendanceBreak.started_at < start)
            | (AttendanceBreak.ended_at > end)
            | AttendanceBreak.ended_at.is_(None),
        )
    ):
        raise ConflictError("Waktu koreksi tidak mencakup istirahat.")
    if await db.scalar(
        select(Record.id).where(
            Record.organization_id == ctx.organization_id,
            Record.employee_id == record.employee_id,
            Record.id != record.id,
            Record.attendance_status.notin_(("rejected", "cancelled")),
            Record.actual_check_in < end,
            (Record.actual_check_out > start)
            | (Record.actual_check_out.is_(None) & (Record.actual_check_in >= start)),
        )
    ):
        raise ConflictError("Koreksi bertumpang tindih dengan penugasan lain.")
    rules = dict(record.policy_snapshot or {})
    window = await engine.policy_window(
        db, record.employee, office, record.attendance_date, now, duty, record, rules
    )
    record.actual_check_in = start
    calc = await engine.checkout_calculation(
        db, record, window, end, rules, rules.get("non_work_reason")
    )
    if calc.attendance_status == "rejected":
        raise ConflictError("Waktu ditolak oleh kebijakan penugasan.")
    record.actual_check_out = end
    record.check_out_status = "accepted"
    record.applied_break_minutes = calc.break_minutes
    record.applied_grace_minutes = calc.applied_grace_minutes
    for field in (
        "late_minutes",
        "actual_work_minutes",
        "early_departure_minutes",
        "overtime_minutes",
    ):
        setattr(record, field, getattr(calc, field))
    return {
        key: getattr(record, key)
        for key in (
            "late_minutes",
            "actual_work_minutes",
            "early_departure_minutes",
            "overtime_minutes",
        )
    }
