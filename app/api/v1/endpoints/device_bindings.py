from uuid import UUID

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.entities import PersonalBinding, User
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas import DeviceBindingResponse, DeviceResetRequest, MessageResponse
from app.services.role_scope import protect_super_admin
from app.services.device_binding_service import get_active_device, reset_device_binding

router = APIRouter(prefix="/admin/users", tags=["Device Bindings"])


@router.get("/{user_id}/device", response_model=DeviceBindingResponse | None)
async def get_user_device(
    user_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if not user or user.deleted_at:
        return None
    ctx.assert_org_access(user.organization_id)
    if not ctx.can_manage_organization(user.organization_id):
        from app.core.exceptions import ForbiddenError
        raise ForbiddenError("HR or super admin permission required")
    await protect_super_admin(db, ctx, user)
    if user.binding_migrated_at is not None:
        binding = await db.scalar(select(PersonalBinding).where(
            PersonalBinding.user_id == user.id, PersonalBinding.organization_id == user.organization_id,
            PersonalBinding.ended_at.is_(None),
        ))
        if binding is None:
            return None
        return DeviceBindingResponse(
            verified=True, id=binding.id, user_id=user.id, device_platform="mobile", device_label=None,
            status=binding.state, bound_at=binding.activated_at, last_seen_at=None,
            revoked_at=None, revoke_reason=None,
        )
    device = await get_active_device(db, user.id)
    if device is None:
        return None
    return DeviceBindingResponse.model_validate(device)


@router.post("/{user_id}/device/reset", response_model=MessageResponse)
async def reset_user_device(
    user_id: UUID,
    payload: DeviceResetRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    user = await db.get(User, user_id)
    if not user or user.deleted_at:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("User not found")
    ctx.assert_org_access(user.organization_id)
    if not ctx.can_manage_organization(user.organization_id):
        from app.core.exceptions import ForbiddenError
        raise ForbiddenError("HR or super admin permission required")
    await protect_super_admin(db, ctx, user)
    await reset_device_binding(db, user=user, actor_user_id=ctx.user.id, reason=payload.reason)
    await db.commit()
    return MessageResponse(message="Device binding reset. User must sign in on a new device.")
