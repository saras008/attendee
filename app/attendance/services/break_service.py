from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import add_exception, get_event_by_idempotency, get_record
from app.attendance.services.audit import log_attendance_audit
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.driver.workday import require_no_trip
from app.models.entities import AttendanceBreak, AttendanceEvent
from app.permissions.context import TenantContext


async def start_break(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    attendance_id: UUID,
    idempotency_key: str,
    now: datetime | None = None,
) -> AttendanceBreak:
    server_now = now or utcnow()
    employee = await require_self_employee(db, ctx)
    record = await get_record(db, ctx, attendance_id, for_update=True)
    if record.employee_id != employee.id:
        raise ConflictError("Attendance record belongs to another employee")
    if record.check_out_status == "pending_review":
        raise ConflictError("Absen pulang sedang menunggu review.")
    if record.actual_check_in is None or record.actual_check_out is not None:
        raise ConflictError("Breaks require an open checked-in record")
    if await get_event_by_idempotency(db, ctx.organization_id, employee.id, idempotency_key):
        raise ConflictError("Idempotency key has already been used")
    existing_open = await db.scalar(
        select(AttendanceBreak).where(
            AttendanceBreak.attendance_record_id == record.id,
            AttendanceBreak.status == "open",
        )
    )
    if existing_open:
        raise ConflictError("An open break already exists")
    snapshot = record.policy_snapshot or {}
    if snapshot.get("driver_location"):
        if snapshot.get("driver_outsourcing"):
            from app.driver.outsourcing import running
            if running(record):
                raise ConflictError("Selesaikan tugas sebelum istirahat.")
        await require_no_trip(db, record)
        if record.check_in_status != "accepted" or record.attendance_status == "rejected":
            raise ConflictError("Absen masuk belum disetujui.")
        if snapshot.get("driver_break_mode") == "automatic":
            raise ConflictError("Istirahat dihitung otomatis sesuai kebijakan Driver.")
    if not snapshot.get("allow_multiple_breaks", False):
        any_break = await db.scalar(
            select(AttendanceBreak.id).where(AttendanceBreak.attendance_record_id == record.id).limit(1)
        )
        if any_break:
            raise ConflictError("Multiple breaks are not allowed by policy")
    item = AttendanceBreak(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        started_at=server_now,
        status="open",
    )
    db.add(item)
    await db.flush()
    db.add(AttendanceEvent(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        event_type="break_start",
        event_timestamp=server_now,
        server_received_at=server_now,
        latitude=record.latitude,
        longitude=record.longitude,
        gps_accuracy_meters=record.gps_accuracy,
        geofence_status="unavailable",
        geofence_result={"status": "unavailable", "reason": "break_event"},
        biometric_status="not_required",
        idempotency_key=idempotency_key,
        source="online",
        metadata_json={"break_id": str(item.id)},
    ))
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.break_started",
        decision="info", actor_user_id=ctx.user.id, employee_id=employee.id,
        attendance_record_id=record.id, after={"break_id": str(item.id)},
    )
    await db.flush()
    return item


async def end_break(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    break_id: UUID,
    idempotency_key: str,
    now: datetime | None = None,
) -> AttendanceBreak:
    server_now = now or utcnow()
    employee = await require_self_employee(db, ctx)
    item = await db.scalar(
        select(AttendanceBreak).where(
            AttendanceBreak.id == break_id,
            AttendanceBreak.organization_id == ctx.organization_id,
            AttendanceBreak.employee_id == employee.id,
        )
    )
    if item is None:
        raise NotFoundError("Break not found")
    if item.status != "open":
        raise ConflictError("Break is already closed")
    if server_now < item.started_at:
        raise ValidationError("Break end cannot precede break start")
    if await get_event_by_idempotency(db, ctx.organization_id, employee.id, idempotency_key):
        raise ConflictError("Idempotency key has already been used")
    record = await get_record(db, ctx, item.attendance_record_id, for_update=True)
    await db.refresh(item)
    if item.status != "open":
        raise ConflictError("Break is already closed")
    if record.check_out_status == "pending_review":
        raise ConflictError("Absen pulang sedang menunggu review.")
    if record.actual_check_out is not None:
        raise ConflictError("Cannot close a break after check-out")
    maximum = int((record.policy_snapshot or {}).get("maximum_break_minutes", 60))
    duration = int((server_now - item.started_at).total_seconds() // 60)
    item.ended_at = server_now
    item.duration_minutes = min(duration, maximum)
    item.status = "closed"
    await db.flush()
    if duration > maximum:
        await add_exception(
            db, organization_id=ctx.organization_id, employee_id=employee.id,
            code="excessive_break", record_id=record.id,
            details={"actual_minutes": duration, "allowed_minutes": maximum},
        )
    db.add(AttendanceEvent(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        event_type="break_end",
        event_timestamp=server_now,
        server_received_at=server_now,
        latitude=record.latitude,
        longitude=record.longitude,
        gps_accuracy_meters=record.gps_accuracy,
        geofence_status="unavailable",
        geofence_result={"status": "unavailable", "reason": "break_event"},
        biometric_status="not_required",
        idempotency_key=idempotency_key,
        source="online",
        metadata_json={"break_id": str(item.id), "duration_minutes": item.duration_minutes},
    ))
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.break_ended",
        decision="info", actor_user_id=ctx.user.id, employee_id=employee.id,
        attendance_record_id=record.id, after={"duration_minutes": item.duration_minutes},
    )
    await db.flush()
    return item


async def list_breaks(
    db: AsyncSession, ctx: TenantContext, *, attendance_id: UUID | None = None
) -> list[AttendanceBreak]:
    stmt = select(AttendanceBreak).where(AttendanceBreak.organization_id == ctx.organization_id)
    if not ({'super_admin', 'hr_admin', 'auditor'} & ctx.roles):
        employee = await require_self_employee(db, ctx)
        stmt = stmt.where(AttendanceBreak.employee_id == employee.id)
    elif attendance_id:
        stmt = stmt.where(AttendanceBreak.attendance_record_id == attendance_id)
    stmt = stmt.order_by(AttendanceBreak.started_at.desc())
    return list((await db.scalars(stmt)).all())
