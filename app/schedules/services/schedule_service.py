from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.attendance.contracts import WorkWindow
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import EmployeeScheduleAssignment, WorkSchedule, WorkScheduleDay
from app.permissions.context import TenantContext
from app.repositories import base, tenant
from app.schedules import repositories
from app.schedules.schemas import WorkScheduleCreate, WorkScheduleUpdate
from app.services._utils import snapshot
from app.services.audit_service import log_audit


def _target_organization_id(ctx: TenantContext, requested: UUID | None) -> UUID:
    """Derive the organization from the token; only a scoped super admin may override it."""
    if requested is None or requested == ctx.organization_id:
        return ctx.organization_id
    if ctx.is_super_admin and requested in ctx.organization_ids:
        return requested
    raise ForbiddenError("Cross-organization access is not allowed")


async def _load(db: AsyncSession, ctx: TenantContext, schedule_id: UUID) -> WorkSchedule:
    schedule = await repositories.get_work_schedule(db, schedule_id)
    if not schedule:
        raise NotFoundError("Schedule not found")
    ctx.assert_org_access(schedule.organization_id)
    return schedule


def _attach_days(schedule: WorkSchedule, days: list[WorkScheduleDay]) -> WorkSchedule:
    # WorkScheduleDay has no ORM relationship in this project; attach for serialization.
    schedule.days = days
    return schedule


async def create(
    db: AsyncSession,
    ctx: TenantContext,
    payload: WorkScheduleCreate,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> WorkSchedule:
    # Accept both (payload, organization_id) and the older (organization_id, payload)
    # calling convention used by some services in this project.
    if isinstance(payload, UUID):
        payload, organization_id = organization_id, payload
    if isinstance(organization_id, Request):
        organization_id, request = None, organization_id
    org_id = _target_organization_id(ctx, organization_id)
    await tenant.require_active_organization(db, org_id)
    ctx.assert_org_access(org_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()

    code = payload.code.upper()
    duplicate = await db.scalar(
        select(WorkSchedule.id).where(
            WorkSchedule.organization_id == org_id, WorkSchedule.code == code
        )
    )
    if duplicate:
        raise ConflictError("Schedule code already exists in this organization")

    schedule = WorkSchedule(
        organization_id=org_id,
        name=payload.name,
        code=code,
        schedule_type=payload.schedule_type,
        timezone=payload.timezone,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        required_minutes=payload.required_minutes,
        core_start_time=payload.core_start_time,
        core_end_time=payload.core_end_time,
        window_start_time=payload.window_start_time,
        window_end_time=payload.window_end_time,
        status=payload.status,
    )
    db.add(schedule)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Schedule code already exists in this organization") from exc

    days: list[WorkScheduleDay] = []
    if payload.schedule_type == "fixed" and payload.days:
        for day in payload.days:
            days.append(
                WorkScheduleDay(
                    organization_id=org_id,
                    schedule_id=schedule.id,
                    weekday=day.weekday,
                    is_working_day=day.is_working_day,
                    start_time=day.start_time,
                    end_time=day.end_time,
                    break_duration_minutes=day.break_duration_minutes,
                    grace_period_minutes=day.grace_period_minutes,
                )
            )
        db.add_all(days)
        try:
            await db.flush()
        except IntegrityError as exc:
            raise ConflictError("Duplicate weekday in schedule definition") from exc

    await db.refresh(schedule)
    _attach_days(schedule, await repositories.list_work_schedule_days(db, schedule.id))
    await log_audit(
        db, ctx, action="schedule.created", resource_type="work_schedule",
        resource_id=schedule.id, organization_id=org_id,
        after=snapshot(schedule), request=request,
    )
    return schedule


async def get(db: AsyncSession, ctx: TenantContext, schedule_id: UUID) -> WorkSchedule:
    schedule = await _load(db, ctx, schedule_id)
    _attach_days(schedule, await repositories.list_work_schedule_days(db, schedule.id))
    await attach_assignment_counts(db, [schedule])
    return schedule


async def attach_assignment_counts(
    db: AsyncSession, schedules: list[WorkSchedule]
) -> None:
    """Attach the number of employee assignments per schedule (single grouped query)."""
    ids = [schedule.id for schedule in schedules]
    if not ids:
        return
    rows = (await db.execute(
        select(EmployeeScheduleAssignment.schedule_id, func.count())
        .where(EmployeeScheduleAssignment.schedule_id.in_(ids))
        .group_by(EmployeeScheduleAssignment.schedule_id)
    )).all()
    counts = dict(rows)
    for schedule in schedules:
        schedule.assignment_count = int(counts.get(schedule.id, 0))


async def list_items(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    schedule_type: str | None = None,
    status: str | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> tuple[list[WorkSchedule], int]:
    stmt = select(WorkSchedule)
    if not ctx.is_super_admin:
        stmt = stmt.where(WorkSchedule.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(WorkSchedule.organization_id == organization_id)
    if schedule_type:
        stmt = stmt.where(WorkSchedule.schedule_type == schedule_type)
    if status:
        stmt = stmt.where(WorkSchedule.status == status)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(WorkSchedule.name).like(pattern),
                func.lower(WorkSchedule.code).like(pattern),
            )
        )
    columns = {
        "created_at": WorkSchedule.created_at,
        "updated_at": WorkSchedule.updated_at,
        "name": WorkSchedule.name,
        "code": WorkSchedule.code,
        "schedule_type": WorkSchedule.schedule_type,
        "status": WorkSchedule.status,
        "effective_from": WorkSchedule.effective_from,
        "effective_until": WorkSchedule.effective_until,
    }
    column = columns.get(sort_by, WorkSchedule.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    items, total = await base.paginate(db, stmt, page, page_size)
    await attach_assignment_counts(db, items)
    return items, total


async def update(
    db: AsyncSession,
    ctx: TenantContext,
    schedule_id: UUID,
    payload: WorkScheduleUpdate,
    request: Request | None = None,
) -> WorkSchedule:
    schedule = await _load(db, ctx, schedule_id)
    ctx.assert_org_manage(schedule.organization_id)
    ctx.assert_read_only()

    data = payload.model_dump(exclude_unset=True)
    # organization_id is intentionally not accepted from the client, and day rows
    # are immutable here so historic schedule definitions are preserved.
    data.pop("organization_id", None)
    data.pop("days", None)
    if "code" in data and data["code"]:
        data["code"] = data["code"].upper()
    effective_from = data.get("effective_from", schedule.effective_from)
    effective_until = data.get("effective_until", schedule.effective_until)
    if effective_until < effective_from:
        raise ValidationError("effective_until must be on or after effective_from")

    changed = {
        key for key, value in data.items() if getattr(schedule, key, None) != value
    }
    if changed and await repositories.attendance_count_for_schedule(db, schedule.id):
        if not changed <= {"name", "status"}:
            raise ConflictError(
                "Schedule is referenced by attendance records; only name and status may change"
            )

    if "code" in data and data["code"] != schedule.code:
        duplicate = await db.scalar(
            select(WorkSchedule.id).where(
                WorkSchedule.organization_id == schedule.organization_id,
                WorkSchedule.code == data["code"],
                WorkSchedule.id != schedule.id,
            )
        )
        if duplicate:
            raise ConflictError("Schedule code already exists in this organization")

    before = snapshot(schedule)
    for key, value in data.items():
        setattr(schedule, key, value)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Schedule update conflicts with existing data") from exc
    await db.refresh(schedule)
    _attach_days(schedule, await repositories.list_work_schedule_days(db, schedule.id))
    await attach_assignment_counts(db, [schedule])
    await log_audit(
        db, ctx, action="schedule.updated", resource_type="work_schedule",
        resource_id=schedule.id, organization_id=schedule.organization_id,
        before=before, after=snapshot(schedule), request=request,
    )
    return schedule


def _tz_for_schedule(schedule: WorkSchedule, org_timezone: str | None) -> tuple[ZoneInfo | timezone, str]:
    candidates = (schedule.timezone, org_timezone, "UTC")
    for candidate in candidates:
        if not candidate:
            continue
        try:
            return ZoneInfo(candidate), candidate
        except (ZoneInfoNotFoundError, ValueError, TypeError):
            continue
    return timezone.utc, "UTC"


def _local_datetime(day: date, value: time | None, tz: ZoneInfo | timezone) -> datetime | None:
    if value is None:
        return None
    return datetime.combine(day, value, tzinfo=tz)


def _utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _window(
    *,
    employee,
    workday: date,
    schedule: WorkSchedule | None,
    tz_name: str,
    kind: str,
    is_working_day: bool,
    non_work_reason: str | None,
    shift_id: UUID | None = None,
    scheduled_start: datetime | None = None,
    scheduled_end: datetime | None = None,
    core_start: datetime | None = None,
    core_end: datetime | None = None,
    window_start: datetime | None = None,
    window_end: datetime | None = None,
    break_minutes: int = 0,
    grace_minutes: int = 0,
) -> WorkWindow:
    return WorkWindow(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        workday=workday,
        timezone=tz_name,
        schedule_id=schedule.id if schedule else None,
        shift_id=shift_id,
        kind=kind,
        is_working_day=is_working_day,
        non_work_reason=non_work_reason,
        scheduled_start=_utc(scheduled_start),
        scheduled_end=_utc(scheduled_end),
        core_start=_utc(core_start),
        core_end=_utc(core_end),
        window_start=_utc(window_start),
        window_end=_utc(window_end),
        required_minutes=schedule.required_minutes if schedule else 0,
        break_minutes=break_minutes,
        grace_minutes=grace_minutes,
    )


async def resolve_work_window(
    db: AsyncSession, employee, workday: date, now: datetime, *, site_timezone: str | None = None
) -> WorkWindow:
    """Resolve the UTC work window for one employee and workday."""
    # `now` is part of the resolver contract; the window itself is anchored to
    # the workday in the schedule's own timezone, never to server local time.
    _ = now
    org = await repositories.get_organization(db, employee.organization_id)
    org_timezone = org.timezone if org else None

    assignment = await repositories.get_effective_schedule_assignment(
        db, employee.id, workday
    )
    if not assignment:
        return _window(
            employee=employee,
            workday=workday,
            schedule=None,
            tz_name=org_timezone or "UTC",
            kind="none",
            is_working_day=False,
            non_work_reason="no_schedule_assignment",
        )

    schedule = await repositories.get_work_schedule(db, assignment.schedule_id)
    if not schedule:
        return _window(
            employee=employee,
            workday=workday,
            schedule=None,
            tz_name=org_timezone or "UTC",
            kind="none",
            is_working_day=False,
            non_work_reason="no_schedule_assignment",
        )

    tz, tz_name = _tz_for_schedule(schedule, org_timezone)
    if site_timezone:
        tz, tz_name = ZoneInfo(site_timezone), site_timezone
    weekday = workday.weekday()

    if schedule.schedule_type == "fixed":
        day_row = await repositories.get_work_schedule_day(db, schedule.id, weekday)
        if not day_row or not day_row.is_working_day:
            return _window(
                employee=employee,
                workday=workday,
                schedule=schedule,
                tz_name=tz_name,
                kind="fixed",
                is_working_day=False,
                non_work_reason="rest_day",
            )
        if day_row.start_time is None or day_row.end_time is None:
            return _window(
                employee=employee,
                workday=workday,
                schedule=schedule,
                tz_name=tz_name,
                kind="fixed",
                is_working_day=False,
                non_work_reason="unconfigured_schedule",
            )
        start = _local_datetime(workday, day_row.start_time, tz)
        end_day = workday
        if day_row.end_time <= day_row.start_time:
            end_day = workday + timedelta(days=1)
        end = _local_datetime(end_day, day_row.end_time, tz)
        return _window(
            employee=employee,
            workday=workday,
            schedule=schedule,
            tz_name=tz_name,
            kind="fixed",
            is_working_day=True,
            non_work_reason=None,
            scheduled_start=start,
            scheduled_end=end,
            break_minutes=day_row.break_duration_minutes,
            grace_minutes=day_row.grace_period_minutes,
        )

    if schedule.schedule_type == "rotating":
        shift = None
        shift_id = None
        shift_assignment = await repositories.get_effective_shift_assignment(
            db, employee.id, workday
        )
        if shift_assignment:
            shift = await repositories.get_shift(db, shift_assignment.shift_id)
            shift_id = shift_assignment.shift_id
        else:
            rotation_assignment = await repositories.get_effective_rotation_assignment(
                db, employee.id, workday
            )
            if rotation_assignment:
                rotation = await repositories.get_rotation(
                    db, rotation_assignment.rotation_id
                )
                if rotation and rotation.cycle_length_days > 0:
                    items = await repositories.list_rotation_items(db, rotation.id)
                    position = (
                        (workday - rotation_assignment.cycle_start_date).days
                        % rotation.cycle_length_days
                    )
                    for item in items:
                        if item.position == position:
                            shift = await repositories.get_shift(db, item.shift_id)
                            shift_id = item.shift_id
                            break
        if not shift:
            return _window(
                employee=employee,
                workday=workday,
                schedule=schedule,
                tz_name=tz_name,
                kind="rotating",
                is_working_day=False,
                non_work_reason="unassigned_shift",
            )
        start = _local_datetime(workday, shift.start_time, tz)
        end_day = workday + timedelta(days=1) if (
            shift.crosses_midnight or shift.end_time <= shift.start_time
        ) else workday
        end = _local_datetime(end_day, shift.end_time, tz)
        return _window(
            employee=employee,
            workday=workday,
            schedule=schedule,
            tz_name=tz_name,
            kind="rotating",
            is_working_day=True,
            non_work_reason=None,
            shift_id=shift_id,
            scheduled_start=start,
            scheduled_end=end,
            break_minutes=shift.break_duration_minutes,
            grace_minutes=shift.grace_period_minutes,
        )

    # Flexible schedules use the required minutes and core/window bounds on the
    # schedule itself. Grace and breaks come from the attendance policy later.
    day_row = await repositories.get_work_schedule_day(db, schedule.id, weekday)
    if day_row and not day_row.is_working_day:
        return _window(
            employee=employee,
            workday=workday,
            schedule=schedule,
            tz_name=tz_name,
            kind="flexible",
            is_working_day=False,
            non_work_reason="rest_day",
        )
    if schedule.core_start_time is None:
        return _window(
            employee=employee,
            workday=workday,
            schedule=schedule,
            tz_name=tz_name,
            kind="flexible",
            is_working_day=False,
            non_work_reason="unconfigured_schedule",
        )
    core_start = _local_datetime(workday, schedule.core_start_time, tz)
    scheduled_end = core_start + timedelta(minutes=schedule.required_minutes)
    core_end = _local_datetime(workday, schedule.core_end_time, tz) if schedule.core_end_time else None
    if core_end is not None and core_end <= core_start:
        core_end = core_end + timedelta(days=1)
    window_start = (
        _local_datetime(workday, schedule.window_start_time, tz)
        if schedule.window_start_time else None
    )
    window_end = (
        _local_datetime(workday, schedule.window_end_time, tz)
        if schedule.window_end_time else None
    )
    if window_start is not None and window_end is not None and window_end <= window_start:
        window_end = window_end + timedelta(days=1)
    return _window(
        employee=employee,
        workday=workday,
        schedule=schedule,
        tz_name=tz_name,
        kind="flexible",
        is_working_day=True,
        non_work_reason=None,
        scheduled_start=core_start,
        scheduled_end=scheduled_end,
        core_start=core_start,
        core_end=core_end,
        window_start=window_start,
        window_end=window_end,
    )


# Explicit aliases for callers that prefer resource-qualified names.
create_schedule = create
get_schedule = get
list_schedules = list_items
update_schedule = update
