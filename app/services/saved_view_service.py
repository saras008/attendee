from uuid import UUID

from fastapi import Request
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import UserSavedView
from app.permissions.context import HR_ADMIN, SUPER_ADMIN, TenantContext
from app.schemas.saved_views import SavedViewCreate
from app.services.audit_service import log_audit

ALLOWED_PAGE_KEYS = {"reports", "attendance", "audit", "employees", "biometrics"}


async def list_views(db: AsyncSession, ctx: TenantContext, page_key: str) -> list[dict]:
    if page_key not in ALLOWED_PAGE_KEYS:
        raise ValidationError("Unsupported saved view page")
    stmt = select(UserSavedView).where(
        UserSavedView.page_key == page_key,
        UserSavedView.organization_id == ctx.organization_id,
        or_(UserSavedView.user_id == ctx.user.id, UserSavedView.is_shared.is_(True)),
    ).order_by(UserSavedView.is_shared.desc(), UserSavedView.updated_at.desc())
    rows = (await db.scalars(stmt)).all()
    items = []
    for row in rows:
        items.append({
            "id": row.id,
            "user_id": row.user_id,
            "organization_id": row.organization_id,
            "page_key": row.page_key,
            "name": row.name,
            "filters": row.filters or {},
            "is_shared": row.is_shared,
            "created_at": row.created_at,
            "updated_at": row.updated_at,
            "can_delete": row.user_id == ctx.user.id or bool({SUPER_ADMIN, HR_ADMIN} & ctx.roles),
        })
    return items


async def create_view(db: AsyncSession, ctx: TenantContext, payload: SavedViewCreate, request: Request | None = None) -> dict:
    ctx.assert_read_only()
    if payload.page_key not in ALLOWED_PAGE_KEYS:
        raise ValidationError("Unsupported saved view page")
    if payload.is_shared and not ({SUPER_ADMIN, HR_ADMIN} & ctx.roles):
        raise ForbiddenError("Only HR or super admin can create shared views")
    existing = await db.scalar(select(UserSavedView).where(
        UserSavedView.user_id == ctx.user.id,
        UserSavedView.page_key == payload.page_key,
        UserSavedView.name == payload.name,
    ))
    if existing:
        raise ConflictError("A saved view with this name already exists")
    view = UserSavedView(
        user_id=ctx.user.id,
        organization_id=ctx.organization_id,
        page_key=payload.page_key,
        name=payload.name,
        filters=payload.filters or {},
        is_shared=payload.is_shared,
    )
    db.add(view)
    await db.flush()
    await log_audit(db, ctx, action="saved_view.created", resource_type="saved_view", resource_id=view.id,
                    organization_id=ctx.organization_id, after={"page_key": view.page_key, "name": view.name, "is_shared": view.is_shared}, request=request)
    return {
        "id": view.id, "user_id": view.user_id, "organization_id": view.organization_id,
        "page_key": view.page_key, "name": view.name, "filters": view.filters or {},
        "is_shared": view.is_shared, "created_at": view.created_at, "updated_at": view.updated_at,
        "can_delete": True,
    }


async def delete_view(db: AsyncSession, ctx: TenantContext, view_id: UUID, request: Request | None = None) -> None:
    ctx.assert_read_only()
    view = await db.get(UserSavedView, view_id)
    if not view or view.organization_id != ctx.organization_id:
        raise NotFoundError("Saved view not found")
    can_delete = view.user_id == ctx.user.id or bool({SUPER_ADMIN, HR_ADMIN} & ctx.roles)
    if not can_delete:
        raise ForbiddenError("You cannot delete this saved view")
    await log_audit(db, ctx, action="saved_view.deleted", resource_type="saved_view", resource_id=view.id,
                    organization_id=view.organization_id, before={"page_key": view.page_key, "name": view.name, "is_shared": view.is_shared}, request=request)
    await db.delete(view)
    await db.flush()
