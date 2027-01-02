"""Read-only calendar integration for holidays and approved leave."""

from datetime import date
from uuid import UUID

from sqlalchemy import case, exists, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CompanyHoliday, LeaveAbsence


async def non_work_reason(
    db: AsyncSession,
    *,
    organization_id: UUID,
    employee_id: UUID,
    workday: date,
) -> str | None:
    """Return the reason a workday is non-working, with holiday precedence.

    This function only reads existing records; it never creates leave or changes
    any approval status.
    """
    # Apply precedence to one database snapshot and avoid a second round trip
    # on ordinary workdays. Neither subquery needs to load an ORM entity.
    holiday = exists().where(
        CompanyHoliday.organization_id == organization_id,
        CompanyHoliday.holiday_date == workday,
        CompanyHoliday.status == "active",
    )
    leave = exists().where(
        LeaveAbsence.organization_id == organization_id,
        LeaveAbsence.employee_id == employee_id,
        LeaveAbsence.status == "approved",
        LeaveAbsence.start_date <= workday,
        LeaveAbsence.end_date >= workday,
    )
    return await db.scalar(select(case((holiday, "holiday"), (leave, "approved_leave"))))
