from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db

from app.core.exceptions import ForbiddenError
from app.core.feature_flags import get_feature_flags, set_feature_flag
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter(prefix="/config", tags=["Configuration"])


class FlagUpdate(BaseModel):
    value: bool


@router.get("/flags")
async def feature_flags(ctx: TenantContext = Depends(get_tenant_context)):
    return await get_feature_flags()


@router.patch("/flags/{name}")
async def update_feature_flag(
    name: str,
    payload: FlagUpdate,
    request: Request,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(get_tenant_context),
):
    if not ctx.is_super_admin:
        raise ForbiddenError("Only super admin can change feature flags")
    from app.services.independent_review import require_review
    flags = await get_feature_flags()
    if name not in flags:
        raise ForbiddenError("Unknown feature flag")
    await require_review(db, ctx, "Konfigurasi keamanan", name, [flags[name], payload.value],
                         f"{name} · {flags[name]} → {payload.value}", global_only=True)
    await db.commit()
    flags = await set_feature_flag(name, payload.value)
    await log_audit(
        db=db,
        request=request,
        ctx=ctx,
        action="config.feature_flag_updated",
        resource_type="feature_flag",
        resource_id=None,
        after={"name": name, "value": payload.value},
    )
    await db.commit()
    return flags
