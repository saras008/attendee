"""Contract-backed dashboard capabilities. Never use the organisation label as a grant."""

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ForbiddenError
from app.core.timezones import local_zone
from app.models.entities import ClientCompany, ClientServiceContract, Employee, Office, Organization
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.common import ServiceLine

router = APIRouter(prefix="/admin/dashboard", tags=["Dashboard"])


async def actor_line(db, ctx, requested=None):
    if not ctx.can_read_dashboard:
        raise ForbiddenError("Akses dashboard diperlukan")
    if ctx.organization_wide_reports:
        return requested
    if ctx.employee_id:
        line = await db.scalar(
            select(Employee.service_line).where(
                Employee.id == ctx.employee_id,
                Employee.user_id == ctx.user.id,
                Employee.organization_id == ctx.organization_id,
                Employee.deleted_at.is_(None),
                Employee.status == "active",
                Employee.employment_status != "terminated",
            )
        )
        if not line:
            raise ForbiddenError("Penempatan layanan tidak aktif")
    elif ctx.roles & {"bujp_admin", "squad_leader", "korlap"}:
        line = "security"
    else:
        # Explicit site-wide administrative and audit grants.
        if ctx.roles & {"office_admin", "auditor"}:
            return requested
        line = await db.scalar(
            select(Organization.service_type).where(Organization.id == ctx.organization_id)
        )
        if not line and ctx.report_office_ids:
            return requested
    if requested and requested != line:
        raise ForbiddenError("Layanan di luar kewenangan")
    return line


async def active_pairs(db, ctx, office_id=None, service_line=None, organization_id=None):
    line = await actor_line(db, ctx, service_line)
    c = ClientServiceContract
    query = (
        select(Office.id, Office.name, Office.timezone, c.service_line, c.start_date, c.end_date)
        .join(c, and_(c.office_id == Office.id, c.organization_id == Office.organization_id))
        .join(
            ClientCompany,
            and_(
                ClientCompany.id == c.client_company_id,
                ClientCompany.organization_id == c.organization_id,
            ),
        )
        .join(Organization, Organization.id == c.organization_id)
        .where(
            Office.deleted_at.is_(None),
            Office.status == "active",
            Organization.deleted_at.is_(None),
            Organization.status == "active",
            ClientCompany.status == "active",
            c.status == "active",
            or_(c.service_line != "driver", Organization.driver_enabled.is_(True)),
        )
    )
    if not ctx.is_super_admin:
        query = query.where(c.organization_id == ctx.organization_id)
    if not ctx.organization_wide_reports:
        query = query.where(Office.id.in_(ctx.report_office_ids))
    if organization_id:
        query = query.where(c.organization_id == organization_id)
    if office_id:
        query = query.where(Office.id == office_id)
    if line:
        query = query.where(c.service_line == line)
    now = datetime.now(UTC)
    result = {}
    for site, name, zone, service, start, end in await db.execute(
        query.order_by(Office.name, Office.id, c.service_line)
    ):
        today = now.astimezone(local_zone(zone)).date()
        if start <= today and (end is None or end >= today):
            result[site, service] = name
    return result


async def require_service(db, ctx, office_id, service_line):
    if (office_id, service_line) not in await active_pairs(db, ctx, office_id, service_line):
        raise ForbiddenError("Lokasi atau kontrak layanan tidak tersedia")
    return await db.get(Office, office_id)


@router.get("/services")
async def service_dashboard(
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    service_line: ServiceLine | None = None,
):
    from sqlalchemy import tuple_

    from app.models.shift_digest import ShiftDigest as Digest

    ctx = ctx.for_report(organization_id)
    pairs = await active_pairs(db, ctx, office_id, service_line, organization_id)
    response.headers["Cache-Control"] = "no-store"
    if not pairs:
        return []
    latest = {}
    if ctx.organization_wide_reports or not ctx.roles.intersection({"supervisor", "squad_leader"}):
        q = (
            select(Digest)
            .where(tuple_(Digest.office_id, Digest.service_line).in_(list(pairs)))
            .distinct(Digest.office_id, Digest.service_line)
            .order_by(Digest.office_id, Digest.service_line, Digest.due_at.desc(), Digest.id)
        )
        latest = {(r.office_id, r.service_line): r for r in await db.scalars(q)}
    items = []
    for (site, service), name in pairs.items():
        snapshot = latest.get((site, service))
        items.append(
            {
                "office_id": site,
                "office_name": name,
                "service_line": service,
                "as_of": snapshot.due_at if snapshot else None,
                "coverage": {k: snapshot.metrics.get(k) for k in ("filled", "need", "shortfall")}
                if snapshot
                else None,
            }
        )
    return items
