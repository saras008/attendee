from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationError
from app.models.entities import (
    Department, Employee, EmployeeOffice, Office, Organization, Position,
)


async def get_organization(db: AsyncSession, organization_id: UUID) -> Organization | None:
    return await db.get(Organization, organization_id)


async def require_active_organization(db: AsyncSession, organization_id: UUID) -> Organization:
    org = await get_organization(db, organization_id)
    if not org or org.deleted_at:
        raise NotFoundError("Organization not found")
    if org.status != "active":
        raise ValidationError("Organization is inactive")
    return org


async def get_office(db: AsyncSession, office_id: UUID) -> Office | None:
    return await db.get(Office, office_id)


async def get_department(db: AsyncSession, department_id: UUID) -> Department | None:
    return await db.get(Department, department_id)


async def get_position(db: AsyncSession, position_id: UUID) -> Position | None:
    return await db.get(Position, position_id)


async def get_employee(db: AsyncSession, employee_id: UUID) -> Employee | None:
    return await db.get(Employee, employee_id)


async def employee_office_ids(db: AsyncSession, employee_id: UUID) -> set[UUID]:
    result = await db.scalars(
        select(EmployeeOffice.office_id).where(EmployeeOffice.employee_id == employee_id)
    )
    return set(result.all())


async def primary_office_id(db: AsyncSession, employee_id: UUID) -> UUID | None:
    return await db.scalar(
        select(EmployeeOffice.office_id).where(
            EmployeeOffice.employee_id == employee_id, EmployeeOffice.is_primary.is_(True)
        )
    )
