from fastapi import Depends
from sqlalchemy import select

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenError
from app.models.entities import Employee, EmployeeOffice, Role, User, UserRole
from app.permissions.context import HR_ADMIN, OFFICE_ADMIN, SUPER_ADMIN, RoleGrantInfo, TenantContext
from sqlalchemy.ext.asyncio import AsyncSession


async def get_tenant_context(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    grants_result = await db.execute(
        select(Role.name, UserRole.organization_id, UserRole.office_id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == user.id)
    )
    grants = [RoleGrantInfo(name=row[0], organization_id=row[1], office_id=row[2])
              for row in grants_result.all()]
    other_grants = tuple(g for g in grants if g.name != SUPER_ADMIN and g.organization_id
                         and g.organization_id != user.organization_id)
    grants = [g for g in grants if g.name == SUPER_ADMIN or g.organization_id == user.organization_id]
    roles = {grant.name for grant in grants}

    employee = await db.scalar(
        select(Employee).where(Employee.user_id == user.id, Employee.deleted_at.is_(None))
    )
    employee_id = employee.id if employee else None
    office_ids: set = set()
    if employee_id:
        office_ids = set(
            (await db.scalars(
                select(EmployeeOffice.office_id).where(EmployeeOffice.employee_id == employee_id)
            )).all()
        )
    return TenantContext(
        user=user,
        roles=roles,
        grants=grants,
        other_grants=other_grants,
        employee_id=employee_id,
        employee_office_ids=office_ids,
    )


async def require_super_admin(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    if SUPER_ADMIN not in ctx.roles:
        raise ForbiddenError("Super admin permission required")
    return ctx


async def require_org_admin(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    if not ({SUPER_ADMIN, HR_ADMIN} & ctx.roles):
        raise ForbiddenError("Organization admin permission required")
    return ctx


async def require_org_manager(ctx: TenantContext = Depends(get_tenant_context)) -> TenantContext:
    if not ({SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN} & ctx.roles):
        raise ForbiddenError("Management permission required")
    return ctx
