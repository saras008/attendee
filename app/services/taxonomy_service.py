from uuid import UUID

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.entities import Department, Employee, Position
from app.permissions.context import TenantContext
from app.repositories import base, tenant
from app.services._utils import snapshot
from app.services.audit_service import log_audit

MODEL_BY_RESOURCE = {"department": Department, "position": Position}
LABEL_BY_RESOURCE = {"department": "Divisi", "position": "Jabatan"}


async def create_item(
    db: AsyncSession, ctx: TenantContext, resource_type: str, organization_id: UUID,
    *, name: str, code: str, description: str | None, request: Request | None = None,
):
    model = MODEL_BY_RESOURCE[resource_type]
    await tenant.require_active_organization(db, organization_id)
    ctx.assert_org_access(organization_id)
    ctx.assert_org_manage(organization_id)
    ctx.assert_read_only()
    code = code.upper()
    exists = await db.scalar(
        select(model.id).where(
            model.organization_id == organization_id, model.code == code,
            model.deleted_at.is_(None),
        )
    )
    if exists:
        raise ConflictError(f"{resource_type} code already exists in this organization")
    item = model(
        organization_id=organization_id, name=name, code=code,
        description=description, status="active",
    )
    db.add(item)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError(f"{resource_type} code already exists in this organization") from exc
    await log_audit(
        db, ctx, action=f"{resource_type}.created", resource_type=resource_type,
        resource_id=item.id, organization_id=organization_id, after=snapshot(item), request=request,
    )
    return item


async def get_item(
    db: AsyncSession, ctx: TenantContext, resource_type: str, item_id: UUID
):
    model = MODEL_BY_RESOURCE[resource_type]
    item = await db.get(model, item_id)
    if not item or item.deleted_at:
        raise NotFoundError(f"{resource_type} not found")
    if not ctx.can_access_organization(item.organization_id):
        raise ForbiddenError(f"Cross-organization {resource_type} access denied")
    return item


async def list_items(
    db: AsyncSession, ctx: TenantContext, resource_type: str, *, page: int, page_size: int,
    organization_id: UUID | None = None, search: str | None = None,
    status: str | None = None, sort_by: str = "created_at", sort_dir: str = "desc",
):
    model = MODEL_BY_RESOURCE[resource_type]
    stmt = select(model).where(model.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(model.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(model.organization_id == organization_id)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(model.name).like(pattern), func.lower(model.code).like(pattern),
            )
        )
    if status:
        stmt = stmt.where(model.status == status)
    columns = {
        "created_at": model.created_at, "name": model.name, "code": model.code,
        "status": model.status,
    }
    column = columns.get(sort_by, model.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    return await base.paginate(db, stmt, page, page_size)


async def update_item(
    db: AsyncSession, ctx: TenantContext, resource_type: str, item_id: UUID,
    *, name: str | None, code: str | None, description: str | None,
    description_provided: bool = False, request: Request | None = None,
):
    item = await get_item(db, ctx, resource_type, item_id)
    ctx.assert_org_manage(item.organization_id)
    ctx.assert_read_only()
    before = snapshot(item)
    if name is not None:
        item.name = name
    if description_provided:
        item.description = description
    if code is not None:
        code = code.upper()
        duplicate = await db.scalar(
            select(type(item).id).where(
                type(item).organization_id == item.organization_id,
                type(item).code == code, type(item).id != item.id,
                type(item).deleted_at.is_(None),
            )
        )
        if duplicate:
            raise ConflictError(f"{resource_type} code already exists in this organization")
        item.code = code
    after = snapshot(item)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError(f"{resource_type} update conflicts with existing data") from exc
    await db.refresh(item)
    await log_audit(
        db, ctx, action=f"{resource_type}.updated", resource_type=resource_type,
        resource_id=item.id, organization_id=item.organization_id,
        before=before, after=after, request=request,
    )
    return item


async def update_status(
    db: AsyncSession, ctx: TenantContext, resource_type: str, item_id: UUID,
    *, status: str, request: Request | None = None,
):
    item = await get_item(db, ctx, resource_type, item_id)
    ctx.assert_org_manage(item.organization_id)
    ctx.assert_read_only()
    before = snapshot(item)
    item.status = status
    if status == "inactive" and resource_type in {"department", "position"}:
        column = Employee.department_id if resource_type == "department" else Employee.position_id
        in_use = await db.scalar(
            select(func.count()).select_from(Employee).where(
                column == item.id, Employee.deleted_at.is_(None)
            )
        )
        if in_use:
            item.status = before["status"]
            raise ConflictError(
                f"{LABEL_BY_RESOURCE[resource_type]} masih digunakan oleh karyawan sehingga tidak dapat dinonaktifkan"
            )
    after = snapshot(item)
    await db.flush()
    await db.refresh(item)
    await log_audit(
        db, ctx, action=f"{resource_type}.status_changed", resource_type=resource_type,
        resource_id=item.id, organization_id=item.organization_id,
        before=before, after=after, request=request,
    )
    return item
