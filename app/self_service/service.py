from datetime import date, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import primary_office_id
from app.attendance.services.policy import employee_policy
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ConflictError, NotFoundError
from app.models.entities import (
    AttendancePolicy,
    EmployeeDailyShift,
    EmployeeScheduleAssignment,
    Organization,
    Office,
    Shift,
    ShiftScheduleWeek,
)
from app.permissions.context import TenantContext
from app.schedules import repositories as schedule_repositories
from app.schedules.matrix_schemas import EmployeeCurrentShiftResponse, PublishedShift


async def _local_today(db: AsyncSession, organization_id: UUID) -> date:
    organization = await db.get(Organization, organization_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    return utcnow().astimezone(ZoneInfo(organization.timezone)).date()


async def current_schedule(
    db: AsyncSession, ctx: TenantContext, on_date: date | None
) -> EmployeeScheduleAssignment:
    employee = await require_self_employee(db, ctx)
    target = on_date or await _local_today(db, employee.organization_id)
    assignment = await schedule_repositories.get_effective_schedule_assignment(db, employee.id, target)
    if assignment is None:
        raise NotFoundError("No schedule assignment effective on this date")
    return assignment


async def _published_daily_shift(
    db: AsyncSession, organization_id: UUID, employee_id: UUID, target: date
) -> EmployeeDailyShift | None:
    try:
        office_id = await primary_office_id(db, employee_id)
    except ConflictError:
        return None
    week_start = target - timedelta(days=target.weekday())
    published = await db.scalar(
        select(ShiftScheduleWeek.id).where(
            ShiftScheduleWeek.organization_id == organization_id,
            ShiftScheduleWeek.office_id == office_id,
            ShiftScheduleWeek.week_start == week_start,
            ShiftScheduleWeek.status == "published",
        )
    )
    if published is None:
        return None
    return await db.scalar(
        select(EmployeeDailyShift).where(
            EmployeeDailyShift.employee_id == employee_id,
            EmployeeDailyShift.work_date == target,
            EmployeeDailyShift.organization_id == organization_id,
            EmployeeDailyShift.shift_id.is_(None) | EmployeeDailyShift.shift_id.in_(
                select(Shift.id).where(Shift.office_id == office_id)
            ),
        )
    )


async def _shift_details(db: AsyncSession, organization_id: UUID, shift_id: UUID | None) -> Shift | None:
    if shift_id is None:
        return None
    return await db.scalar(
        select(Shift).where(Shift.organization_id == organization_id, Shift.id == shift_id)
    )


def _shift_response(
    target: date, source: str, shift_id: UUID | None, shift: Shift | None
) -> EmployeeCurrentShiftResponse:
    return EmployeeCurrentShiftResponse(
        work_date=target,
        source=source,
        is_off=shift_id is None,
        shift_id=shift_id,
        shift_name=shift.name if shift else None,
        shift_code=shift.code if shift else None,
        start_time=shift.start_time if shift else None,
        end_time=shift.end_time if shift else None,
        crosses_midnight=shift.crosses_midnight if shift else None,
    )


async def current_shift(
    db: AsyncSession, ctx: TenantContext, on_date: date | None
) -> EmployeeCurrentShiftResponse:
    employee = await require_self_employee(db, ctx)
    target = on_date
    if target is None:
        try:
            site = await primary_office_id(db, employee.id)
        except ConflictError:
            site = None
        zone = await db.scalar(select(Office.timezone).where(
            Office.id == site, Office.organization_id == employee.organization_id,
            Office.deleted_at.is_(None),
        )) if site else None
        target = (utcnow().astimezone(ZoneInfo(zone)).date() if zone
                  else await _local_today(db, employee.organization_id))

    published = await _published_daily_shift(db, employee.organization_id, employee.id, target)
    if published is not None:
        shift = await _shift_details(db, employee.organization_id, published.shift_id)
        result = _shift_response(target, "published_schedule", published.shift_id, shift)
        if shift and published.additional_shift_ids:
            templates = {str(row.id): row for row in await db.scalars(select(Shift).where(
                Shift.organization_id == employee.organization_id,
                Shift.office_id == shift.office_id,
                Shift.id.in_([UUID(key) for key in published.additional_shift_ids]),
            ))}
            for key in published.additional_shift_ids:
                extra = templates.get(key)
                if not extra:
                    raise ConflictError("Template tambahan tidak sesuai dengan lokasi.")
                result.additional_shifts.append(PublishedShift(
                    shift_id=extra.id, shift_name=extra.name, shift_code=extra.code,
                    start_time=extra.start_time, end_time=extra.end_time,
                    crosses_midnight=extra.crosses_midnight,
                ))
        return result

    assignment = await schedule_repositories.get_effective_shift_assignment(db, employee.id, target)
    if assignment is None:
        raise NotFoundError("No shift assignment effective on this date")
    shift = await _shift_details(db, employee.organization_id, assignment.shift_id)
    return _shift_response(target, "assignment", assignment.shift_id, shift)


async def effective_policy(
    db: AsyncSession, ctx: TenantContext, on_date: date | None
) -> AttendancePolicy:
    employee = await require_self_employee(db, ctx)
    target = on_date or await _local_today(db, employee.organization_id)
    office_id = await primary_office_id(db, employee.id)
    return await employee_policy(
        db,
        employee=employee,
        office_id=office_id,
        on_date=target,
        now=utcnow(),
    )
