from datetime import datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.models.entities import (
    ClientCompany,
    ClientServiceContract,
    Department,
    Employee,
    Organization,
)
from app.permissions.context import POSITION_READ_ROLES, TenantContext
from app.services import taxonomy_service


def _assert_department_read(ctx: TenantContext) -> None:
    if not ctx.roles.intersection(POSITION_READ_ROLES):
        raise ForbiddenError("Department directory access required")


async def create(db, ctx, organization_id, payload, request: Request | None = None):
    return await taxonomy_service.create_item(
        db, ctx, "department", organization_id,
        name=payload.name, code=payload.code, description=payload.description, request=request,
    )


async def get(db: AsyncSession, ctx: TenantContext, department_id: UUID):
    _assert_department_read(ctx)
    return await taxonomy_service.get_item(db, ctx, "department", department_id)


async def list_items(db, ctx, **kwargs):
    _assert_department_read(ctx)
    return await taxonomy_service.list_items(db, ctx, "department", **kwargs)


async def overview(db: AsyncSession, ctx: TenantContext):
    if not ctx.is_super_admin:
        raise ForbiddenError("Only super_admin can view the cross-organization department overview")

    today = datetime.now(timezone.utc).date()
    department_stats = (
        select(
            Department.organization_id.label("organization_id"),
            func.count(Department.id).label("total"),
            func.coalesce(
                func.sum(case((Department.status == "active", 1), else_=0)), 0
            ).label("active"),
            func.coalesce(
                func.sum(case((Department.status == "inactive", 1), else_=0)), 0
            ).label("inactive"),
        )
        .where(Department.deleted_at.is_(None))
        .group_by(Department.organization_id)
        .subquery()
    )
    employee_stats = (
        select(
            Employee.organization_id.label("organization_id"),
            func.sum(case((Employee.department_id.is_(None), 1), else_=0)).label("unassigned"),
        )
        .where(
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
        .group_by(Employee.organization_id)
        .subquery()
    )
    department_employee_counts = (
        select(
            Employee.organization_id.label("organization_id"),
            Employee.department_id.label("department_id"),
            func.count(Employee.id).label("employee_count"),
        )
        .where(
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
            Employee.department_id.is_not(None),
        )
        .group_by(Employee.organization_id, Employee.department_id)
        .subquery()
    )
    service_contract_rows = (
        await db.execute(
            select(
                ClientServiceContract.organization_id,
                ClientServiceContract.service_line,
                func.count(ClientServiceContract.id),
            )
            .join(
                ClientCompany,
                and_(
                    ClientCompany.organization_id == ClientServiceContract.organization_id,
                    ClientCompany.id == ClientServiceContract.client_company_id,
                ),
            )
            .where(
                ClientCompany.status == "active",
                ClientServiceContract.status == "active",
                ClientServiceContract.start_date <= today,
                or_(
                    ClientServiceContract.end_date.is_(None),
                    ClientServiceContract.end_date >= today,
                ),
            )
            .group_by(
                ClientServiceContract.organization_id,
                ClientServiceContract.service_line,
            )
        )
    ).all()
    contracted_services_by_org: dict[UUID, list[dict[str, str | int]]] = {}
    for organization_id, service_line, count in service_contract_rows:
        contracted_services_by_org.setdefault(organization_id, []).append(
            {"service_line": service_line, "active_contracts": int(count)}
        )

    organization_rows = (
        await db.execute(
            select(
                Organization.id.label("organization_id"),
                Organization.name.label("organization_name"),
                Organization.code.label("organization_code"),
                Organization.status.label("organization_status"),
                Organization.service_type.label("service_type"),
                func.coalesce(department_stats.c.total, 0).label("departments_total"),
                func.coalesce(department_stats.c.active, 0).label("departments_active"),
                func.coalesce(department_stats.c.inactive, 0).label("departments_inactive"),
                func.coalesce(employee_stats.c.unassigned, 0).label("employees_without_department"),
            )
            .outerjoin(
                department_stats,
                department_stats.c.organization_id == Organization.id,
            )
            .outerjoin(
                employee_stats,
                employee_stats.c.organization_id == Organization.id,
            )
            .where(Organization.deleted_at.is_(None))
            .order_by(Organization.name)
        )
    ).mappings().all()
    organizations = [
        {
            key: row[key]
            for key in (
                "organization_id",
                "organization_name",
                "organization_code",
                "organization_status",
                "service_type",
            )
        }
        | {
            key: int(row[key] or 0)
            for key in (
                "departments_total",
                "departments_active",
                "departments_inactive",
                "employees_without_department",
            )
        }
        for row in organization_rows
    ]
    for organization in organizations:
        organization["contracted_services"] = contracted_services_by_org.get(
            organization["organization_id"], []
        )

    headcount_rows = (
        await db.execute(
            select(
                Department.id.label("department_id"),
                Department.organization_id.label("organization_id"),
                func.coalesce(department_employee_counts.c.employee_count, 0).label("employee_count"),
            )
            .outerjoin(
                department_employee_counts,
                (department_employee_counts.c.organization_id == Department.organization_id)
                & (department_employee_counts.c.department_id == Department.id),
            )
            .where(Department.deleted_at.is_(None))
        )
    ).mappings().all()
    headcounts = [
        {
            "department_id": row["department_id"],
            "organization_id": row["organization_id"],
            "employee_count": int(row["employee_count"] or 0),
        }
        for row in headcount_rows
    ]
    return {
        "organizations_total": len(organizations),
        "organizations_active": sum(
            organization["organization_status"] == "active"
            for organization in organizations
        ),
        "organizations_with_departments": sum(
            organization["departments_total"] > 0 for organization in organizations
        ),
        "departments_total": sum(
            organization["departments_total"] for organization in organizations
        ),
        "departments_active": sum(
            organization["departments_active"] for organization in organizations
        ),
        "departments_in_inactive_organizations": sum(
            organization["departments_total"]
            for organization in organizations
            if organization["organization_status"] == "inactive"
        ),
        "employees_without_department": sum(
            organization["employees_without_department"] for organization in organizations
        ),
        "organizations": organizations,
        "department_employee_counts": headcounts,
    }


async def update(db, ctx, department_id, payload, request: Request | None = None):
    return await taxonomy_service.update_item(
        db, ctx, "department", department_id,
        name=payload.name, code=payload.code, description=payload.description,
        description_provided="description" in payload.model_fields_set, request=request,
    )


async def update_status(db, ctx, department_id, status, request: Request | None = None):
    return await taxonomy_service.update_status(
        db, ctx, "department", department_id, status=status, request=request
    )
