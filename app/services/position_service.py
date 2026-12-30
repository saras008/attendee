from datetime import datetime, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.models.entities import (
    ClientCompany, ClientServiceContract, Employee, Organization, Position,
)
from app.permissions.context import (
    POSITION_METRICS_ROLES, POSITION_READ_ROLES, TenantContext,
)
from app.services import taxonomy_service


def _assert_position_read(ctx: TenantContext) -> None:
    if not ctx.roles.intersection(POSITION_READ_ROLES):
        raise ForbiddenError("Position directory access required")


async def create(db, ctx, organization_id, payload, request: Request | None = None):
    return await taxonomy_service.create_item(
        db, ctx, "position", organization_id,
        name=payload.name, code=payload.code, description=payload.description, request=request,
    )


async def get(db, ctx, position_id):
    _assert_position_read(ctx)
    return await taxonomy_service.get_item(db, ctx, "position", position_id)


async def list_items(db, ctx, **kwargs):
    _assert_position_read(ctx)
    return await taxonomy_service.list_items(db, ctx, "position", **kwargs)


async def overview(db: AsyncSession, ctx: TenantContext):
    if not ctx.roles.intersection(POSITION_METRICS_ROLES):
        raise ForbiddenError("Position metrics access required")

    today = datetime.now(timezone.utc).date()
    position_stats = (
        select(
            Position.organization_id.label("organization_id"),
            func.count(Position.id).label("total"),
            func.coalesce(
                func.sum(case((Position.status == "active", 1), else_=0)), 0
            ).label("active"),
        )
        .where(Position.deleted_at.is_(None))
        .group_by(Position.organization_id)
        .subquery()
    )
    employee_stats = (
        select(
            Employee.organization_id.label("organization_id"),
            func.sum(case((Employee.position_id.is_(None), 1), else_=0)).label("unassigned"),
        )
        .where(
            Employee.deleted_at.is_(None),
            Employee.status == "active",
            Employee.employment_status == "active",
        )
        .group_by(Employee.organization_id)
        .subquery()
    )
    employee_counts = (
        select(
            Position.id.label("position_id"),
            Position.organization_id.label("organization_id"),
            func.count(Employee.id).label("employee_count"),
        )
        .outerjoin(
            Employee,
            and_(
                Employee.position_id == Position.id,
                Employee.organization_id == Position.organization_id,
                Employee.deleted_at.is_(None),
                Employee.status == "active",
                Employee.employment_status == "active",
            ),
        )
        .where(Position.deleted_at.is_(None))
        .group_by(Position.id, Position.organization_id)
        .subquery()
    )
    contract_statement = (
        select(
            ClientServiceContract.organization_id,
            ClientServiceContract.service_line,
            func.count(ClientServiceContract.id).label("active_contracts"),
            func.count(func.distinct(ClientServiceContract.client_company_id)).label(
                "active_clients"
            ),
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
    if not ctx.is_super_admin:
        contract_statement = contract_statement.where(
            ClientServiceContract.organization_id.in_(ctx.organization_ids)
        )
    contract_rows = (await db.execute(contract_statement)).all()
    contracted_services: dict[UUID, list[dict[str, str | int]]] = {}
    for organization_id, service_line, contract_count, client_count in contract_rows:
        contracted_services.setdefault(organization_id, []).append(
            {
                "service_line": service_line,
                "active_contracts": int(contract_count),
                "active_clients": int(client_count),
            }
        )

    organization_statement = (
        select(
            Organization.id.label("organization_id"),
            Organization.name.label("organization_name"),
            Organization.code.label("organization_code"),
            Organization.status.label("organization_status"),
            Organization.service_type.label("service_type"),
            func.coalesce(position_stats.c.total, 0).label("positions_total"),
            func.coalesce(position_stats.c.active, 0).label("positions_active"),
            func.coalesce(employee_stats.c.unassigned, 0).label(
                "employees_without_position"
            ),
        )
        .outerjoin(
            position_stats,
            position_stats.c.organization_id == Organization.id,
        )
        .outerjoin(
            employee_stats,
            employee_stats.c.organization_id == Organization.id,
        )
        .where(Organization.deleted_at.is_(None))
    )
    if not ctx.is_super_admin:
        organization_statement = organization_statement.where(
            Organization.id.in_(ctx.organization_ids)
        )
    organization_rows = (
        await db.execute(organization_statement.order_by(Organization.name))
    ).mappings().all()
    organizations = [
        {
            "organization_id": row["organization_id"],
            "organization_name": row["organization_name"],
            "organization_code": row["organization_code"],
            "organization_status": row["organization_status"],
            "service_type": row["service_type"],
            "positions_total": int(row["positions_total"] or 0),
            "positions_active": int(row["positions_active"] or 0),
            "employees_without_position": int(row["employees_without_position"] or 0),
            "contracted_services": contracted_services.get(row["organization_id"], []),
        }
        for row in organization_rows
    ]

    headcount_statement = (
        select(
            Position.id.label("position_id"),
            Position.organization_id.label("organization_id"),
            func.coalesce(employee_counts.c.employee_count, 0).label("employee_count"),
        )
        .outerjoin(
            employee_counts,
            and_(
                employee_counts.c.position_id == Position.id,
                employee_counts.c.organization_id == Position.organization_id,
            ),
        )
        .where(Position.deleted_at.is_(None))
    )
    if not ctx.is_super_admin:
        headcount_statement = headcount_statement.where(
            Position.organization_id.in_(ctx.organization_ids)
        )
    headcount_rows = (await db.execute(headcount_statement)).mappings().all()
    headcounts = [
        {
            "position_id": row["position_id"],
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
        "positions_total": sum(
            organization["positions_total"] for organization in organizations
        ),
        "positions_active": sum(
            organization["positions_active"] for organization in organizations
        ),
        "employees_without_position": sum(
            organization["employees_without_position"] for organization in organizations
        ),
        "organizations": organizations,
        "position_employee_counts": headcounts,
    }


async def update(db, ctx, position_id, payload, request: Request | None = None):
    return await taxonomy_service.update_item(
        db, ctx, "position", position_id,
        name=payload.name, code=payload.code, description=payload.description,
        description_provided="description" in payload.model_fields_set, request=request,
    )


async def update_status(db, ctx, position_id, status, request: Request | None = None):
    return await taxonomy_service.update_status(
        db, ctx, "position", position_id, status=status, request=request
    )
