from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ValidationError
from app.models.entities import Department, Employee, Office, Organization, Position
from app.permissions.context import POSITION_READ_ROLES, TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.services import scoped_employee_ids
from app.repositories import tenant

router = APIRouter(prefix="/search", tags=["Search"])


@router.get("")
async def global_search(
    q: str = Query(..., min_length=2, max_length=100),
    limit: int = Query(default=5, ge=1, le=10),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    q_clean = q.strip()
    if len(q_clean) < 2:
        raise ValidationError("Search query must be at least 2 characters")
    like = f"%{q_clean.lower()}%"
    results: list[dict] = []

    # Employees (scoped)
    emp_scope = scoped_employee_ids(ctx)
    emp_stmt = select(Employee).where(
        Employee.id.in_(emp_scope),
        or_(
            func.lower(Employee.full_name).like(like),
            func.lower(Employee.employee_number).like(like),
            func.lower(func.coalesce(Employee.email, "")).like(like),
        ),
    ).order_by(Employee.full_name).limit(limit)
    for e in (await db.scalars(emp_stmt)).all():
        results.append({"type": "employee", "id": str(e.id), "label": e.full_name, "description": f"{e.employee_number} · {e.email or 'No email'}", "href": f"/employees/{e.id}"})

    # Offices (scoped by org)
    org_ids = list(ctx.organization_ids)
    if org_ids:
        off_stmt = select(Office).where(Office.deleted_at.is_(None), Office.organization_id.in_(org_ids), or_(func.lower(Office.name).like(like), func.lower(Office.code).like(like))).limit(limit)
        for o in (await db.scalars(off_stmt)).all():
            if ctx.can_access_office(o.organization_id, o.id):
                results.append({"type": "office", "id": str(o.id), "label": o.name, "description": f"{o.code} · {o.address or 'No address'}", "href": "/offices"})

    # Organizations
    org_stmt = select(Organization).where(Organization.deleted_at.is_(None), or_(func.lower(Organization.name).like(like), func.lower(Organization.code).like(like)))
    if not ctx.is_super_admin:
        org_stmt = org_stmt.where(Organization.id.in_(org_ids))
    for o in (await db.scalars(org_stmt.limit(limit))).all():
        results.append({"type": "organization", "id": str(o.id), "label": o.name, "description": o.code, "href": "/organizations"})

    # Departments/Positions (scoped by org and taxonomy read permission)
    if ctx.roles.intersection(POSITION_READ_ROLES):
        def name_or_code(model):
            return or_(func.lower(model.name).like(like), func.lower(model.code).like(like))

        dep_stmt = select(Department).where(Department.deleted_at.is_(None), name_or_code(Department))
        pos_stmt = select(Position).where(Position.deleted_at.is_(None), name_or_code(Position))
        if not ctx.is_super_admin:
            dep_stmt = dep_stmt.where(Department.organization_id.in_(org_ids))
            pos_stmt = pos_stmt.where(Position.organization_id.in_(org_ids))
        for d in (await db.scalars(dep_stmt.limit(limit))).all():
            results.append({"type": "department", "id": str(d.id), "label": d.name, "description": d.code, "href": "/structure?tab=departments"})
        for p in (await db.scalars(pos_stmt.limit(limit))).all():
            results.append({"type": "position", "id": str(p.id), "label": p.name, "description": p.code, "href": "/structure?tab=positions"})

    # Stable order: employees, offices, organizations, departments, positions
    order = {"employee": 0, "office": 1, "organization": 2, "department": 3, "position": 4}
    results.sort(key=lambda r: order.get(r["type"], 9))
    return {"items": results[: limit * 5], "query": q_clean}
