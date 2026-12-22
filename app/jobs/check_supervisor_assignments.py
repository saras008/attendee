import asyncio

from sqlalchemy import exists, select
from sqlalchemy.orm import aliased

from app.core.database import AsyncSessionLocal
from app.models.entities import Employee, Role, UserRole
from app.permissions.context import SUPERVISOR


async def main() -> None:
    """Read-only report of active employees whose manager link is missing or invalid."""
    async with AsyncSessionLocal() as db:
        manager = aliased(Employee)
        has_supervisor_role = exists().where(
            UserRole.user_id == manager.user_id,
            UserRole.organization_id == manager.organization_id,
            UserRole.role_id == Role.id,
            Role.name == SUPERVISOR,
        )
        base = (
            select(Employee.employee_number, Employee.full_name)
            .where(Employee.status == "active", Employee.deleted_at.is_(None))
        )
        without_manager = await db.execute(
            base.where(Employee.manager_id.is_(None)).order_by(Employee.employee_number)
        )
        invalid_manager = await db.execute(
            select(Employee.employee_number, Employee.full_name, manager.employee_number)
            .join(manager, manager.id == Employee.manager_id)
            .where(
                Employee.status == "active",
                Employee.deleted_at.is_(None),
                ~(
                    (manager.status == "active")
                    & (manager.deleted_at.is_(None))
                    & manager.user_id.is_not(None)
                    & has_supervisor_role
                ),
            )
            .order_by(Employee.employee_number)
        )

        missing = list(without_manager.all())
        invalid = list(invalid_manager.all())

    print(f"Employees without manager: {len(missing)}")
    for number, name in missing:
        print(f"  - {number} {name}")
    print(f"Employees with invalid manager: {len(invalid)}")
    for number, name, manager_number in invalid:
        print(f"  - {number} {name} -> manager {manager_number}")


if __name__ == "__main__":
    asyncio.run(main())
