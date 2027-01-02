from functools import cache

from fastapi import Depends
from sqlalchemy import and_, bindparam, null, select

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.exceptions import ForbiddenError
from app.models.entities import Employee, EmployeeOffice, Role, User, UserRole
from app.permissions.context import HR_ADMIN, OFFICE_ADMIN, SUPER_ADMIN, RoleGrantInfo, TenantContext
from sqlalchemy.ext.asyncio import AsyncSession


@cache
def _tenant_scope_query():
    # One fresh snapshot, with additive rows instead of grants × placements.
    # Keep foreign grants separate and retain employees without any placements.
    grant_rows = (
        select(Role.name, UserRole.organization_id, UserRole.office_id, null())
        .join(UserRole, UserRole.role_id == Role.id)
        .where(UserRole.user_id == bindparam("scope_user_id"))
    )
    placements = (
        select(null(), Employee.organization_id, EmployeeOffice.office_id, Employee.id)
        .select_from(Employee)
        .outerjoin(EmployeeOffice, and_(
            EmployeeOffice.employee_id == Employee.id,
            EmployeeOffice.organization_id == Employee.organization_id,
        ))
        .where(
            Employee.user_id == bindparam("scope_user_id"),
            Employee.organization_id == bindparam("scope_org_id"),
            Employee.deleted_at.is_(None),
        )
    )
    return grant_rows.union_all(placements)


async def get_tenant_context(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TenantContext:
    grants = []
    employee_id = None
    office_ids = set()
    rows = await db.execute(
        _tenant_scope_query(), {"scope_user_id": user.id, "scope_org_id": user.organization_id}
    )
    for name, organization, office, employee in rows:
        if employee is None:
            grants.append(RoleGrantInfo(name=name, organization_id=organization, office_id=office))
        else:
            employee_id = employee
            if office is not None:
                office_ids.add(office)
    other_grants = tuple(g for g in grants if g.name != SUPER_ADMIN and g.organization_id
                         and g.organization_id != user.organization_id)
    grants = [g for g in grants if g.name == SUPER_ADMIN or g.organization_id == user.organization_id]
    roles = {grant.name for grant in grants}

    pic_contract_id = None
    if "client_viewer" in roles:
        from app.client_portal.pic import permitted_ids
        from app.core.exceptions import ForbiddenError

        allowed = await permitted_ids(db, user.id)
        if allowed is not None:
            if len(allowed) != 1 or roles != {"client_viewer"} or employee_id or other_grants:
                raise ForbiddenError("Masa akses atau profil PIC tidak berlaku")
            pic_contract_id = next(iter(allowed))

    return TenantContext(
        pic_contract_id=pic_contract_id,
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
