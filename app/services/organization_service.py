from uuid import UUID

from fastapi import Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.entities import Employee, Organization
from app.permissions.context import TenantContext
from app.repositories import base
from app.schemas.organization import OrganizationConfigUpdate, OrganizationCreate, OrganizationUpdate
from app.services._utils import snapshot
from app.services.audit_service import log_audit


async def _by_code(db: AsyncSession, code: str) -> Organization | None:
    return await db.scalar(select(Organization).where(Organization.code == code.upper()))


async def create(
    db: AsyncSession, ctx: TenantContext, payload: OrganizationCreate, request: Request | None = None
) -> Organization:
    if not ctx.is_super_admin:
        raise ForbiddenError("Only super_admin can create organizations")
    code = payload.code.upper()
    if await _by_code(db, code):
        raise ConflictError("Organization code already exists")
    org = Organization(
        name=payload.name,
        code=code,
        description=payload.description,
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        address=payload.address,
        timezone=payload.timezone,
        status="active",
        service_type=payload.service_type,
    )
    db.add(org)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Organization code already exists") from exc
    from app.attendance.services.policy import ensure_default_policy
    await ensure_default_policy(db, org.id)
    await log_audit(
        db, ctx, action="organization.created", resource_type="organization",
        resource_id=org.id, organization_id=org.id, after=snapshot(org), request=request,
    )
    return org


async def get(db: AsyncSession, ctx: TenantContext, organization_id: UUID) -> Organization:
    org = await db.get(Organization, organization_id)
    if not org or org.deleted_at:
        raise NotFoundError("Organization not found")
    ctx.assert_org_access(organization_id)
    return org


async def list_items(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int,
    search: str | None = None, status: str | None = None,
    sort_by: str = "created_at", sort_dir: str = "desc",
) -> tuple[list[Organization], int]:
    stmt = select(Organization).where(Organization.deleted_at.is_(None))
    if not ctx.is_super_admin:
        stmt = stmt.where(Organization.id.in_(ctx.organization_ids))
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(
            or_(
                func.lower(Organization.name).like(pattern),
                func.lower(Organization.code).like(pattern),
            )
        )
    if status:
        stmt = stmt.where(Organization.status == status)
    columns = {
        "created_at": Organization.created_at, "name": Organization.name,
        "code": Organization.code, "status": Organization.status,
    }
    column = columns.get(sort_by, Organization.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    return await base.paginate(db, stmt, page, page_size)


async def update(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID,
    payload: OrganizationUpdate, request: Request | None = None,
) -> Organization:
    org = await get(db, ctx, organization_id)
    ctx.assert_org_manage(organization_id)
    ctx.assert_read_only()
    before = snapshot(org)
    data = payload.model_dump(exclude_unset=True)
    if "email" in data:
        data["email"] = str(data["email"]) if data["email"] else None
    for key, value in data.items():
        setattr(org, key, value)
    after = snapshot(org)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Organization update conflicts with existing data") from exc
    await db.refresh(org)
    await log_audit(
        db, ctx, action="organization.updated", resource_type="organization",
        resource_id=org.id, organization_id=org.id, before=before, after=after,
        request=request,
    )
    return org


async def update_status(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID,
    status: str, request: Request | None = None,
) -> Organization:
    org = await get(db, ctx, organization_id)
    if not ctx.is_super_admin:
        raise ForbiddenError("Only super_admin can change organization status")
    before = snapshot(org)
    org.status = status
    if status == "inactive":
        employees = await db.scalar(
            select(func.count()).select_from(Employee).where(Employee.organization_id == organization_id)
        )
        if employees:
            org.status = before["status"]
            raise ConflictError("Organization with employees cannot be deactivated")
    after = snapshot(org)
    await db.flush()
    await db.refresh(org)
    await log_audit(
        db, ctx, action="organization.status_changed", resource_type="organization",
        resource_id=org.id, organization_id=org.id, before=before, after=after,
        request=request,
    )
    return org


async def update_config(
    db: AsyncSession, ctx: TenantContext, organization_id: UUID,
    payload: OrganizationConfigUpdate, request: Request | None = None,
) -> Organization:
    org = await get(db, ctx, organization_id)
    ctx.assert_org_manage(organization_id)
    ctx.assert_read_only()
    before = snapshot(org)
    data = payload.model_dump(exclude_unset=True)
    if data.get("selfie_retention_configured") is True and not data.get("selfie_retention_days"):
        if not org.selfie_retention_days:
            raise ConflictError("selfie_retention_days is required when enabling retention")
    for key, value in data.items():
        setattr(org, key, value)
    after = snapshot(org)
    await db.flush()
    await db.refresh(org)
    await log_audit(
        db, ctx, action="organization.config_updated", resource_type="organization",
        resource_id=org.id, organization_id=org.id, before=before, after=after,
        request=request,
    )
    return org
