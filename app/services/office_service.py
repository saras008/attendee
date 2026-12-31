from uuid import UUID

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.entities import Employee, Office
from app.permissions.context import OFFICE_ADMIN, TenantContext
from app.repositories import base, tenant
from app.schemas.office import OfficeCreate, OfficeUpdate
from app.services._utils import snapshot
from app.services.audit_service import log_audit


async def _get_scoped(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await tenant.get_office(db, office_id)
    if not office or office.deleted_at:
        raise NotFoundError("Office not found")
    if not ctx.can_access_office(
        office.organization_id, office.id, await tenant.employee_office_ids(db, ctx.employee_id)
        if ctx.employee_id else set()
    ):
        raise ForbiddenError("Cross-organization or out-of-scope office access denied")
    return office


async def _assert_pic(db: AsyncSession, organization_id: UUID, pic_employee_id: UUID | None) -> None:
    if pic_employee_id is None:
        return
    exists = await db.scalar(
        select(Employee.id).where(
            Employee.organization_id == organization_id, Employee.id == pic_employee_id,
            Employee.deleted_at.is_(None),
        )
    )
    if not exists:
        raise NotFoundError("PIC employee not found in this organization")


async def create(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID,
    payload: OfficeCreate, request: Request | None = None,
) -> Office:
    await tenant.require_active_organization(db, organization_id)
    ctx.assert_org_access(organization_id)
    ctx.assert_org_manage(organization_id)
    ctx.assert_read_only()
    code = payload.code.upper()
    exists = await db.scalar(
        select(Office.id).where(
            Office.organization_id == organization_id, Office.code == code,
            Office.deleted_at.is_(None),
        )
    )
    if exists:
        raise ConflictError("Office code already exists in this organization")
    await _assert_pic(db, organization_id, payload.pic_employee_id)
    office = Office(
        organization_id=organization_id,
        name=payload.name,
        code=code,
        region=payload.region,
        pic_employee_id=payload.pic_employee_id,
        address=payload.address,
        latitude=payload.latitude,
        longitude=payload.longitude,
        geofence_radius=payload.geofence_radius,
        geofence_override_enabled=payload.geofence_override_enabled,
        timezone=payload.timezone,
        weekly_scheduled_minutes_limit=payload.weekly_scheduled_minutes_limit,
        status=payload.status,
    )
    db.add(office)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Office code already exists in this organization") from exc
    from app.attendance.services.policy import ensure_default_policy
    await ensure_default_policy(db, organization_id)
    await log_audit(
        db, ctx, action="office.created", resource_type="office", resource_id=office.id,
        organization_id=organization_id, after=snapshot(office), request=request,
    )
    return office


async def get(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    return await _get_scoped(db, ctx, office_id)


async def list_items(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int,
    organization_id: UUID | None = None, search: str | None = None,
    status: str | None = None, sort_by: str = "created_at", sort_dir: str = "desc",
) -> tuple[list[Office], int]:
    stmt = select(Office).where(Office.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(Office.organization_id.in_(ctx.organization_ids))
    if OFFICE_ADMIN in ctx.roles:
        allowed = ctx.office_ids or ctx.employee_office_ids
        stmt = stmt.where(Office.id.in_(allowed)) if allowed else stmt.where(False)
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(Office.organization_id == organization_id)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Office.name).like(pattern), func.lower(Office.code).like(pattern),
                func.lower(func.coalesce(Office.address, "")).like(pattern),
            )
        )
    if status:
        stmt = stmt.where(Office.status == status)
    columns = {
        "created_at": Office.created_at, "name": Office.name, "code": Office.code,
        "geofence_radius": Office.geofence_radius, "status": Office.status,
    }
    column = columns.get(sort_by, Office.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc(), Office.id)
    result, total = await base.paginate(db, stmt, page, page_size)
    return result, total


async def update(
    db: AsyncSession, ctx: TenantContext, office_id: UUID,
    payload: OfficeUpdate, request: Request | None = None,
) -> Office:
    office = await _get_scoped(db, ctx, office_id)
    if not ctx.can_manage_office(office.organization_id, office.id):
        raise ForbiddenError("Office management permission required")
    ctx.assert_read_only()
    before = snapshot(office)
    data = payload.model_dump(exclude_unset=True)
    if "pic_employee_id" in data:
        await _assert_pic(db, office.organization_id, data["pic_employee_id"])
    if "code" in data:
        data["code"] = data["code"].upper()
        duplicate = await db.scalar(
            select(Office.id).where(
                Office.organization_id == office.organization_id,
                Office.code == data["code"], Office.id != office.id,
                Office.deleted_at.is_(None),
            )
        )
        if duplicate:
            raise ConflictError("Office code already exists in this organization")
    for key, value in data.items():
        setattr(office, key, value)
    after = snapshot(office)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Office update conflicts with existing data") from exc
    await db.refresh(office)
    await log_audit(
        db, ctx, action="office.updated", resource_type="office", resource_id=office.id,
        organization_id=office.organization_id, before=before, after=after,
        request=request,
    )
    return office


async def update_status(
    db: AsyncSession, ctx: TenantContext, office_id: UUID,
    status: str, request: Request | None = None,
) -> Office:
    office = await _get_scoped(db, ctx, office_id)
    if not ctx.can_manage_office(office.organization_id, office.id):
        raise ForbiddenError("Office management permission required")
    ctx.assert_read_only()
    before = snapshot(office)
    office.status = status
    after = snapshot(office)
    await db.flush()
    await db.refresh(office)
    await log_audit(
        db, ctx, action="office.status_changed", resource_type="office", resource_id=office.id,
        organization_id=office.organization_id, before=before, after=after,
        request=request,
    )
    return office
