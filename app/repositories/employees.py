from collections import defaultdict
from uuid import UUID

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, EmployeeOffice
from app.permissions.context import TenantContext
from app.permissions.context import (
    AUDITOR, BUJP_ADMIN, EMPLOYEE, HR_ADMIN, KORLAP, OFFICE_ADMIN,
    SQUAD_LEADER, SUPERVISOR,
)


def build_employee_query(
    ctx: TenantContext,
    *,
    search: str | None = None,
    status: str | None = None,
    department_id: UUID | None = None,
    position_id: UUID | None = None,
    office_id: UUID | None = None,
    service_line: str | None = None,
    search_contact: bool = True,
    has_account: bool | None = None,
) -> Select:
    stmt = select(Employee).where(Employee.deleted_at.is_(None))

    if not ctx.is_super_admin:
        stmt = stmt.where(Employee.organization_id.in_(ctx.organization_ids))
    if ctx.is_super_admin or HR_ADMIN in ctx.roles or AUDITOR in ctx.roles:
        pass
    elif OFFICE_ADMIN in ctx.roles or ctx.roles & {BUJP_ADMIN, SQUAD_LEADER, KORLAP}:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if not allowed:
            stmt = stmt.where(False)
        else:
            stmt = stmt.where(
                Employee.id.in_(
                    select(EmployeeOffice.employee_id).where(
                        EmployeeOffice.organization_id.in_(ctx.organization_ids),
                        EmployeeOffice.office_id.in_(allowed),
                    )
                )
            )
    elif SUPERVISOR in ctx.roles and ctx.employee_id:
        stmt = stmt.where(Employee.manager_id == ctx.employee_id)
    elif EMPLOYEE in ctx.roles or not ctx.roles:
        if not ctx.employee_id:
            stmt = stmt.where(False)
        else:
            stmt = stmt.where(Employee.id == ctx.employee_id)
    else:
        stmt = stmt.where(False)

    if search:
        pattern = f"%{search.lower()}%"
        from sqlalchemy import or_, func
        search_fields = [
            func.lower(Employee.full_name).like(pattern),
            func.lower(Employee.employee_number).like(pattern),
        ]
        if search_contact:
            search_fields.append(func.lower(func.coalesce(Employee.email, "")).like(pattern))
        stmt = stmt.where(or_(*search_fields))
    if status:
        stmt = stmt.where(Employee.status == status)
    if has_account is not None:
        stmt = stmt.where(Employee.user_id.isnot(None) if has_account else Employee.user_id.is_(None))
    if department_id:
        stmt = stmt.where(Employee.department_id == department_id)
    if position_id:
        stmt = stmt.where(Employee.position_id == position_id)
    if service_line:
        stmt = stmt.where(Employee.service_line == service_line)
    if office_id:
        stmt = stmt.where(
            Employee.id.in_(
                select(EmployeeOffice.employee_id).where(EmployeeOffice.office_id == office_id)
            )
        )
    return stmt


async def employee_office_map(db: AsyncSession, employee_ids: list[UUID]) -> dict[UUID, set[UUID]]:
    if not employee_ids:
        return {}
    result = await db.execute(
        select(EmployeeOffice.employee_id, EmployeeOffice.office_id).where(
            EmployeeOffice.employee_id.in_(employee_ids)
        )
    )
    mapping: dict[UUID, set[UUID]] = defaultdict(set)
    for employee_id, office_id in result.all():
        mapping[employee_id].add(office_id)
    return dict(mapping)
