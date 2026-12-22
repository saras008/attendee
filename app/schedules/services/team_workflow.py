from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendanceRecord, CleaningActivity, CleaningArea, CleaningAreaAssignment, Employee,
    Office, RosterAssignment, RosterPost, Shift, ShiftExceptionRequest, ShiftScheduleWeek,
)
from app.permissions.context import TenantContext
from app.schedules.matrix_schemas import (
    SchedulingPolicy, ShiftExceptionDecision, ShiftMatrixPublishRequest, TeamAssignmentChange,
)
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit


async def _hr_office(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await matrix._office_in_scope(db, ctx, office_id)
    if not matrix.can_decide_exceptions(ctx, office):
        raise ForbiddenError("Pengaturan penjadwalan memerlukan akses HR.")
    ctx.assert_read_only()
    return office


async def save_policy(db, ctx, office_id, policy: SchedulingPolicy, request: Request):
    office = await _hr_office(db, ctx, office_id)
    active_ids = {shift.id for shift in await matrix._active_shifts(db, office.organization_id)}
    destinations = {(entry["service_line"], entry["id"]) for entry in await matrix.scheduling_destinations(db, office)}
    keys = {(target.service_line, target.shift_id, target.destination_id) for target in policy.staffing_targets}
    if len(keys) != len(policy.staffing_targets) or any(shift_id not in active_ids for _, shift_id, _ in keys):
        raise ValidationError("Gunakan satu target per layanan dan template shift aktif.")
    if any(destination and (line, destination) not in destinations for line, _, destination in keys):
        raise ValidationError("Pos atau area harus aktif dan sesuai layanan lokasi.")
    office.scheduling_policy = policy.model_dump(mode="json")
    await log_audit(db, ctx, action="shift_matrix.policy_updated", resource_type="office",
                    resource_id=office.id, organization_id=office.organization_id,
                    after=office.scheduling_policy, request=request)
    return policy


async def exceptions(db, ctx, office_id):
    office = await _hr_office(db, ctx, office_id)
    return [
        dict(id=item.id, week_start=week.week_start, status=item.status, reason=item.reason,
             decision_reason=item.decision_reason, requested_by=name, affected=len(item.employee_ids),
             stale=item.expected_updated_at != week.updated_at)
        for item, week, name in (await db.execute(
            select(ShiftExceptionRequest, ShiftScheduleWeek, Employee.full_name)
            .join(ShiftScheduleWeek, ShiftScheduleWeek.id == ShiftExceptionRequest.week_id)
            .outerjoin(Employee, (Employee.user_id == ShiftExceptionRequest.requested_by)
                       & (Employee.organization_id == office.organization_id))
            .where(ShiftScheduleWeek.office_id == office.id)
            .order_by(ShiftExceptionRequest.created_at.desc()).limit(100)
        )).all()
    ]


async def decide_exception(db, ctx, office_id, exception_id, decision: ShiftExceptionDecision, request):
    office = await _hr_office(db, ctx, office_id)
    item, week = (await db.execute(
        select(ShiftExceptionRequest, ShiftScheduleWeek)
        .join(ShiftScheduleWeek, ShiftScheduleWeek.id == ShiftExceptionRequest.week_id)
        .where(ShiftExceptionRequest.id == exception_id, ShiftScheduleWeek.office_id == office.id)
        .with_for_update(of=ShiftExceptionRequest)
    )).one_or_none() or (None, None)
    if item is None:
        raise NotFoundError("Pengajuan tidak ditemukan.")
    if item.status != "pending":
        raise ConflictError("Pengajuan sudah diputuskan.")
    reason = decision.reason.strip()
    if len(reason) < 3:
        raise ValidationError("Masukkan alasan keputusan.")
    if decision.approved:
        await matrix.publish_week(db, ctx, ShiftMatrixPublishRequest(
            office_id=office.id, week_start=week.week_start,
            expected_updated_at=item.expected_updated_at,
        ), request=request, approved_employee_ids={UUID(value) for value in item.employee_ids})
    item.status = "approved" if decision.approved else "rejected"
    item.reviewed_by = ctx.user.id
    item.decided_at = datetime.now(timezone.utc)
    item.decision_reason = reason
    await log_audit(db, ctx, action=f"shift_matrix.exception_{item.status}", resource_type="shift_exception_request",
                    resource_id=item.id, organization_id=office.organization_id, after={"reason": reason}, request=request)
    return {"status": item.status}


def _timezone(office: Office) -> ZoneInfo:
    try:
        return ZoneInfo(office.timezone)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("Asia/Jakarta")


async def today_team(db, ctx, office_id):
    office = await matrix._office_in_scope(db, ctx, office_id)
    scope = matrix._employee_scope(ctx, office).subquery()
    day = datetime.now(_timezone(office)).date()
    monday = day - timedelta(days=day.weekday())
    week = await db.scalar(matrix._week_query(office, monday))
    cells = await matrix._saved_cells(db, scope, day, day) if week and week.status == "published" else {}
    leave = await matrix._leave_days(db, scope, day, day)
    records = {}
    for employee_id, event, status in (await db.execute(select(
        AttendanceRecord.employee_id, AttendanceRecord.attendance_type, AttendanceRecord.status,
    ).where(
        AttendanceRecord.office_id == office.id, AttendanceRecord.attendance_date == day,
        AttendanceRecord.employee_id.in_(select(scope.c.id)), AttendanceRecord.status != "rejected",
    ))).all():
        records.setdefault(employee_id, {})[event] = status
    duties = {}
    for assignment, name in (await db.execute(
        select(RosterAssignment, RosterPost.name).join(RosterPost, RosterPost.id == RosterAssignment.post_id)
        .where(RosterAssignment.employee_id.in_(select(scope.c.id)), RosterAssignment.office_id == office.id,
               RosterAssignment.duty_date == day, RosterAssignment.status.not_in(("replaced", "cancelled")))
    )).all():
        areas = (await db.scalars(select(CleaningArea.name).join(
            CleaningAreaAssignment, CleaningAreaAssignment.cleaning_area_id == CleaningArea.id
        ).where(CleaningAreaAssignment.roster_assignment_id == assignment.id,
                CleaningAreaAssignment.status == "active"))).all()
        duties.setdefault(assignment.employee_id, []).append(
            dict(id=assignment.id, label=", ".join(areas) if areas else name,
                 editable=assignment.status == "assigned" and assignment.attendance_record_id is None,
                 replaces_id=assignment.previous_employee_id, service_line=assignment.service_line,
                 updated_at=assignment.updated_at)
        )
    names = dict((await db.execute(select(scope.c.id, scope.c.full_name).order_by(scope.c.full_name))).all())
    shift_names = dict((await db.execute(select(Shift.id, Shift.name).where(
        Shift.organization_id == office.organization_id, Shift.id.in_(set(cells.values()) - {None}),
    ))).all())
    destinations = await matrix.scheduling_destinations(db, office)
    service_lines = set((await db.scalars(select(scope.c.service_line))).all())
    return dict(
        date=day, office_name=office.name,
        destinations=[entry for entry in destinations if entry["service_line"] in service_lines],
        members=[
            dict(id=id_, name=name, shift=shift_names.get(cells.get((id_, day))),
                 attendance="Cuti" if (id_, day) in leave else
                 "Sudah pulang" if "check_out" in records.get(id_, {}) else
                 "Sudah masuk" if "check_in" in records.get(id_, {}) else "Belum absen",
                 duties=[{**duty, "replaces": names.get(duty["replaces_id"])} for duty in duties.get(id_, [])])
            for id_, name in names.items()
        ],
    )


async def change_assignment(db, ctx, payload: TeamAssignmentChange, request: Request):
    office = await matrix._office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    if bool(payload.replacement_employee_id) == bool(payload.destination_id) or len(payload.reason.strip()) < 3:
        raise ValidationError("Pilih satu perubahan dan masukkan alasan.")
    await db.execute(select(Office.id).where(Office.id == office.id).with_for_update())
    scope = matrix._employee_scope(ctx, office).subquery()
    team = set((await db.scalars(select(scope.c.id))).all())
    day = datetime.now(_timezone(office)).date()
    duty = await db.scalar(select(RosterAssignment).where(
        RosterAssignment.id == payload.assignment_id, RosterAssignment.office_id == office.id,
        RosterAssignment.employee_id.in_(team), RosterAssignment.duty_date == day,
    ).with_for_update())
    if duty is None:
        raise NotFoundError("Penugasan hari ini tidak ditemukan dalam tim.")
    if (duty.status != "assigned" or duty.attendance_record_id or duty.employee_id != payload.expected_employee_id
        or (payload.expected_updated_at and payload.expected_updated_at != duty.updated_at)):
        raise ConflictError("Penugasan sudah berubah atau sudah berjalan.")
    areas = (await db.scalars(select(CleaningAreaAssignment).where(
        CleaningAreaAssignment.roster_assignment_id == duty.id, CleaningAreaAssignment.status == "active",
    ).with_for_update())).all()
    started = await db.scalar(select(CleaningActivity.id).where(
        CleaningActivity.area_assignment_id.in_([area.id for area in areas])
    ).limit(1))
    if started:
        raise ConflictError("Area sudah memiliki aktivitas tercatat.")
    before = {"employee_id": str(duty.employee_id), "destination_id": str(duty.post_id)}
    if payload.replacement_employee_id:
        replacement = await db.get(Employee, payload.replacement_employee_id)
        if (replacement is None or replacement.id not in team or replacement.id == duty.employee_id
            or replacement.service_line != duty.service_line):
            raise ValidationError("Pilih pengganti aktif dari tim dan layanan yang sama.")
        occupied = await db.scalar(select(RosterAssignment.id).where(
            RosterAssignment.employee_id == replacement.id, RosterAssignment.status.not_in(("cancelled", "replaced")),
            RosterAssignment.planned_start < duty.planned_end, RosterAssignment.planned_end > duty.planned_start,
        ).limit(1))
        monday = day - timedelta(days=day.weekday())
        week = await db.scalar(matrix._week_query(office, monday))
        published = await matrix._saved_cells(db, scope, day, day) if week and week.status == "published" else {}
        shift_id = published.get((replacement.id, day))
        shift = await db.get(Shift, shift_id) if shift_id else None
        leave = await matrix._leave_days(db, scope, day, day)
        if occupied or not shift or (replacement.id, day) in leave:
            raise ConflictError("Pengganti harus memiliki shift terbit, bebas bentrok, dan tidak sedang cuti.")
        start, end = matrix._window(day, shift, _timezone(office))
        if start > duty.planned_start or end < duty.planned_end:
            raise ConflictError("Jam shift pengganti tidak mencakup penugasan.")
        duty.previous_employee_id = duty.employee_id
        duty.employee_id = replacement.id
    elif duty.service_line == "cleaning":
        area = await db.get(CleaningArea, payload.destination_id)
        if len(areas) != 1 or not area or area.office_id != office.id or area.status != "active":
            raise ValidationError("Pilih area aktif pada lokasi yang sama untuk penugasan dengan satu area.")
        before["destination_id"] = str(areas[0].cleaning_area_id)
        areas[0].cleaning_area_id = area.id
    else:
        post = await db.get(RosterPost, payload.destination_id)
        if not post or post.office_id != office.id or post.service_line != duty.service_line or post.status != "active":
            raise ValidationError("Pilih pos aktif pada lokasi dan layanan yang sama.")
        duty.post_id = post.id
    duty.updated_at = datetime.now(timezone.utc)
    await log_audit(db, ctx, action="shift_matrix.assignment_changed", resource_type="roster_assignment",
                    resource_id=duty.id, organization_id=office.organization_id, before=before,
                    after={"employee_id": str(duty.employee_id), "destination_id": str(payload.destination_id or duty.post_id),
                           "reason": payload.reason.strip()}, request=request)
    return {"status": "updated"}
