from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AttendanceRecord, EmployeeScheduleAssignment, EmployeeShiftAssignment, Organization,
    Shift, ShiftRotation, ShiftRotationAssignment, ShiftRotationItem, WorkSchedule,
    WorkScheduleDay,
)


async def get_organization(db: AsyncSession, organization_id: UUID) -> Organization | None:
    return await db.get(Organization, organization_id)


async def get_work_schedule(db: AsyncSession, schedule_id: UUID) -> WorkSchedule | None:
    return await db.get(WorkSchedule, schedule_id)


async def get_shift(db: AsyncSession, shift_id: UUID) -> Shift | None:
    return await db.get(Shift, shift_id)


async def get_rotation(db: AsyncSession, rotation_id: UUID) -> ShiftRotation | None:
    return await db.get(ShiftRotation, rotation_id)


async def list_work_schedule_days(
    db: AsyncSession, schedule_id: UUID
) -> list[WorkScheduleDay]:
    result = await db.scalars(
        select(WorkScheduleDay)
        .where(WorkScheduleDay.schedule_id == schedule_id)
        .order_by(WorkScheduleDay.weekday.asc())
    )
    return list(result.all())


async def get_work_schedule_day(
    db: AsyncSession, schedule_id: UUID, weekday: int
) -> WorkScheduleDay | None:
    return await db.scalar(
        select(WorkScheduleDay).where(
            WorkScheduleDay.schedule_id == schedule_id,
            WorkScheduleDay.weekday == weekday,
        )
    )


async def list_rotation_items(db: AsyncSession, rotation_id: UUID) -> list[ShiftRotationItem]:
    result = await db.scalars(
        select(ShiftRotationItem)
        .where(ShiftRotationItem.rotation_id == rotation_id)
        .order_by(ShiftRotationItem.position.asc())
    )
    return list(result.all())


async def get_rotation_item_by_position(
    db: AsyncSession, rotation_id: UUID, position: int
) -> ShiftRotationItem | None:
    return await db.scalar(
        select(ShiftRotationItem).where(
            ShiftRotationItem.rotation_id == rotation_id,
            ShiftRotationItem.position == position,
        )
    )


async def count_rotation_items(db: AsyncSession, rotation_id: UUID) -> int:
    total = await db.scalar(
        select(func.count(ShiftRotationItem.id)).where(
            ShiftRotationItem.rotation_id == rotation_id
        )
    )
    return int(total or 0)


async def get_schedule_assignment(
    db: AsyncSession, assignment_id: UUID
) -> EmployeeScheduleAssignment | None:
    return await db.get(EmployeeScheduleAssignment, assignment_id)


async def get_shift_assignment(
    db: AsyncSession, assignment_id: UUID
) -> EmployeeShiftAssignment | None:
    return await db.get(EmployeeShiftAssignment, assignment_id)


async def list_schedule_assignments(
    db: AsyncSession, employee_id: UUID
) -> list[EmployeeScheduleAssignment]:
    result = await db.scalars(
        select(EmployeeScheduleAssignment)
        .where(EmployeeScheduleAssignment.employee_id == employee_id)
        .order_by(EmployeeScheduleAssignment.effective_from.desc())
    )
    return list(result.all())


async def list_shift_assignments(
    db: AsyncSession, employee_id: UUID
) -> list[EmployeeShiftAssignment]:
    result = await db.scalars(
        select(EmployeeShiftAssignment)
        .where(EmployeeShiftAssignment.employee_id == employee_id)
        .order_by(EmployeeShiftAssignment.effective_from.desc())
    )
    return list(result.all())


async def get_effective_schedule_assignment(
    db: AsyncSession, employee_id: UUID, on_date: date
) -> EmployeeScheduleAssignment | None:
    return await db.scalar(
        select(EmployeeScheduleAssignment)
        .where(
            EmployeeScheduleAssignment.employee_id == employee_id,
            EmployeeScheduleAssignment.effective_from <= on_date,
            EmployeeScheduleAssignment.effective_until >= on_date,
        )
        .order_by(
            EmployeeScheduleAssignment.effective_from.desc(),
            EmployeeScheduleAssignment.created_at.desc(),
        )
    )


async def get_effective_shift_assignment(
    db: AsyncSession, employee_id: UUID, on_date: date
) -> EmployeeShiftAssignment | None:
    return await db.scalar(
        select(EmployeeShiftAssignment)
        .where(
            EmployeeShiftAssignment.employee_id == employee_id,
            EmployeeShiftAssignment.effective_from <= on_date,
            EmployeeShiftAssignment.effective_until >= on_date,
        )
        .order_by(
            EmployeeShiftAssignment.effective_from.desc(),
            EmployeeShiftAssignment.created_at.desc(),
        )
    )


async def get_effective_rotation_assignment(
    db: AsyncSession, employee_id: UUID, on_date: date
) -> ShiftRotationAssignment | None:
    return await db.scalar(
        select(ShiftRotationAssignment)
        .where(
            ShiftRotationAssignment.employee_id == employee_id,
            ShiftRotationAssignment.effective_from <= on_date,
            ShiftRotationAssignment.effective_until >= on_date,
        )
        .order_by(
            ShiftRotationAssignment.effective_from.desc(),
            ShiftRotationAssignment.created_at.desc(),
        )
    )


async def find_overlapping_schedule_assignment(
    db: AsyncSession,
    employee_id: UUID,
    effective_from: date,
    effective_until: date,
    *,
    exclude_id: UUID | None = None,
) -> EmployeeScheduleAssignment | None:
    stmt = select(EmployeeScheduleAssignment).where(
        EmployeeScheduleAssignment.employee_id == employee_id,
        EmployeeScheduleAssignment.effective_from < effective_until,
        effective_from < EmployeeScheduleAssignment.effective_until,
    )
    if exclude_id is not None:
        stmt = stmt.where(EmployeeScheduleAssignment.id != exclude_id)
    return await db.scalar(stmt)


async def find_overlapping_shift_assignment(
    db: AsyncSession,
    employee_id: UUID,
    effective_from: date,
    effective_until: date,
    *,
    exclude_id: UUID | None = None,
) -> EmployeeShiftAssignment | None:
    stmt = select(EmployeeShiftAssignment).where(
        EmployeeShiftAssignment.employee_id == employee_id,
        EmployeeShiftAssignment.effective_from <= effective_until,
        effective_from <= EmployeeShiftAssignment.effective_until,
    )
    if exclude_id is not None:
        stmt = stmt.where(EmployeeShiftAssignment.id != exclude_id)
    return await db.scalar(stmt)


async def attendance_count_for_schedule(db: AsyncSession, schedule_id: UUID) -> int:
    total = await db.scalar(
        select(func.count(AttendanceRecord.id)).where(
            AttendanceRecord.schedule_id == schedule_id
        )
    )
    return int(total or 0)


async def attendance_count_for_shift(db: AsyncSession, shift_id: UUID) -> int:
    total = await db.scalar(
        select(func.count(AttendanceRecord.id)).where(AttendanceRecord.shift_id == shift_id)
    )
    return int(total or 0)
