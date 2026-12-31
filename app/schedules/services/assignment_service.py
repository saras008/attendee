from datetime import date, datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    ConflictError, ForbiddenError, NotFoundError, ValidationError,
)
from app.models.entities import Employee, EmployeeScheduleAssignment, EmployeeShiftAssignment
from app.permissions.context import TenantContext
from app.repositories import base, tenant
from app.schedules import repositories
from app.schedules.schemas import (
    EmployeeScheduleAssignmentCreate, EmployeeShiftAssignmentCreate,
)
from app.services._utils import snapshot
from app.services.audit_service import log_audit


async def _manageable_employee(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID
) -> Employee:
    employee = await tenant.get_employee(db, employee_id)
    if not employee or employee.deleted_at:
        raise NotFoundError("Employee not found")
    ctx.assert_org_access(employee.organization_id)
    office_ids = await tenant.employee_office_ids(db, employee.id)
    if not ctx.can_manage_employee(employee.organization_id, office_ids):
        raise ForbiddenError("Employee management permission required")
    return employee


def _validate_dates(effective_from: date, effective_until: date) -> None:
    if effective_until < effective_from:
        raise ValidationError("effective_until must be on or after effective_from")


async def create_schedule_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    payload: EmployeeScheduleAssignmentCreate,
    request: Request | None = None,
) -> EmployeeScheduleAssignment:
    employee = await _manageable_employee(db, ctx, employee_id)
    ctx.assert_read_only()
    if employee.status != "active" or employee.employment_status == "terminated":
        raise ValidationError("Inactive employee cannot be assigned")
    _validate_dates(payload.effective_from, payload.effective_until)

    schedule = await repositories.get_work_schedule(db, payload.schedule_id)
    if not schedule:
        raise NotFoundError("Schedule not found")
    ctx.assert_org_access(schedule.organization_id)
    if schedule.organization_id != employee.organization_id:
        raise ValidationError("Schedule belongs to a different organization")

    if await repositories.find_overlapping_schedule_assignment(
        db, employee.id, payload.effective_from, payload.effective_until
    ):
        raise ConflictError("Employee already has a schedule for this date range")

    assignment = EmployeeScheduleAssignment(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        schedule_id=schedule.id,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        assigned_by=ctx.user.id,
    )
    db.add(assignment)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Employee already has a schedule for this date range") from exc
    await db.refresh(assignment)
    await log_audit(
        db, ctx, action="employee_schedule_assignment.created",
        resource_type="employee_schedule_assignment", resource_id=assignment.id,
        organization_id=employee.organization_id, after=snapshot(assignment), request=request,
    )
    return assignment


async def list_schedule_assignments(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    *,
    page: int,
    page_size: int,
    sort_by: str = "effective_from",
    sort_dir: str = "desc",
) -> tuple[list[EmployeeScheduleAssignment], int]:
    employee = await _manageable_employee(db, ctx, employee_id)
    stmt = select(EmployeeScheduleAssignment).where(
        EmployeeScheduleAssignment.employee_id == employee.id
    )
    columns = {
        "created_at": EmployeeScheduleAssignment.created_at,
        "effective_from": EmployeeScheduleAssignment.effective_from,
        "effective_until": EmployeeScheduleAssignment.effective_until,
    }
    column = columns.get(sort_by, EmployeeScheduleAssignment.effective_from)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    return await base.paginate(db, stmt, page, page_size)


async def get_current_schedule_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    on_date: date | None = None,
) -> EmployeeScheduleAssignment:
    employee = await _manageable_employee(db, ctx, employee_id)
    target_date = on_date or datetime.now(timezone.utc).date()
    assignment = await repositories.get_effective_schedule_assignment(
        db, employee.id, target_date
    )
    if not assignment:
        raise NotFoundError("No schedule assignment effective on this date")
    return assignment


async def create_shift_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    payload: EmployeeShiftAssignmentCreate,
    request: Request | None = None,
) -> EmployeeShiftAssignment:
    employee = await _manageable_employee(db, ctx, employee_id)
    ctx.assert_read_only()
    if employee.status != "active" or employee.employment_status == "terminated":
        raise ValidationError("Inactive employee cannot be assigned")
    _validate_dates(payload.effective_from, payload.effective_until)

    from app.schedules.services.shift_service import require_site
    ctx.assert_org_manage(employee.organization_id)
    await require_site(db, ctx, employee.organization_id, payload.office_id, write=True)
    await db.refresh(employee, with_for_update=True)
    shift = await repositories.get_shift(db, payload.shift_id)
    if not shift:
        raise NotFoundError("Shift not found")
    await db.refresh(shift, with_for_update={"read": True})
    ctx.assert_org_access(shift.organization_id)
    if shift.organization_id != employee.organization_id:
        raise ValidationError("Shift belongs to a different organization")

    if (shift.office_id != payload.office_id or shift.status != "active"
            or payload.office_id not in await tenant.employee_office_ids(db, employee.id)
            or not ctx.can_manage_office(employee.organization_id, payload.office_id)):
        raise ValidationError("Pilih template aktif di lokasi penempatan karyawan")
    if await repositories.find_overlapping_shift_assignment(
        db, employee.id, payload.effective_from, payload.effective_until
    ):
        raise ConflictError("Employee already has a shift for this date range")

    assignment = EmployeeShiftAssignment(
        office_id=payload.office_id,
        organization_id=employee.organization_id,
        employee_id=employee.id,
        shift_id=shift.id,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        assigned_by=ctx.user.id,
    )
    db.add(assignment)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Employee already has a shift for this date range") from exc
    await db.refresh(assignment)
    await log_audit(
        db, ctx, action="employee_shift_assignment.created",
        resource_type="employee_shift_assignment", resource_id=assignment.id,
        organization_id=employee.organization_id, after=snapshot(assignment), request=request,
    )
    return assignment


async def list_shift_assignments(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    *,
    page: int,
    page_size: int,
    sort_by: str = "effective_from",
    sort_dir: str = "desc",
) -> tuple[list[EmployeeShiftAssignment], int]:
    employee = await _manageable_employee(db, ctx, employee_id)
    stmt = select(EmployeeShiftAssignment).where(
        EmployeeShiftAssignment.employee_id == employee.id
    )
    columns = {
        "created_at": EmployeeShiftAssignment.created_at,
        "effective_from": EmployeeShiftAssignment.effective_from,
        "effective_until": EmployeeShiftAssignment.effective_until,
    }
    column = columns.get(sort_by, EmployeeShiftAssignment.effective_from)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    return await base.paginate(db, stmt, page, page_size)


async def get_current_shift_assignment(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: UUID,
    on_date: date | None = None,
) -> EmployeeShiftAssignment:
    employee = await _manageable_employee(db, ctx, employee_id)
    target_date = on_date or datetime.now(timezone.utc).date()
    assignment = await repositories.get_effective_shift_assignment(
        db, employee.id, target_date
    )
    if not assignment:
        raise NotFoundError("No shift assignment effective on this date")
    return assignment


create_employee_schedule = create_schedule_assignment
list_employee_schedules = list_schedule_assignments
create_employee_shift = create_shift_assignment
list_employee_shifts = list_shift_assignments
