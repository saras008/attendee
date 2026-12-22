from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.entities import User
from app.permissions.context import TenantContext
from app.permissions.dependencies import require_super_admin
from app.services.storage_profile_service import (
    check_storage_target,
    get_active_target,
    get_storage_settings,
    save_storage_profile,
)

router = APIRouter(prefix="/admin", tags=["Administration"])


class StorageSettingsUpdate(BaseModel):
    backend: Literal["local", "s3"]
    label: str | None = Field(default=None, max_length=100)
    bucket: str | None = Field(default=None, max_length=255)
    region: str | None = Field(default=None, max_length=100)
    endpoint_url: str | None = Field(default=None, max_length=500)
    access_key_id: str | None = Field(default=None, max_length=200)
    secret_access_key: str | None = Field(default=None, max_length=500)


@router.get("/overview")
async def overview(user: User = Depends(require_roles("super_admin", "hr_admin"))):
    return {
        "message": "Admin access granted",
        "organization_id": str(user.organization_id),
        "user": user.email,
    }


@router.get("/storage-settings")
async def read_storage_settings(
    _ctx: TenantContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    return await get_storage_settings(db)


@router.put("/storage-settings")
async def update_storage_settings(
    payload: StorageSettingsUpdate,
    request: Request,
    ctx: TenantContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    await save_storage_profile(
        db,
        ctx,
        backend=payload.backend,
        label=payload.label,
        bucket=payload.bucket,
        region=payload.region,
        endpoint_url=payload.endpoint_url,
        access_key_id=payload.access_key_id,
        secret_access_key=payload.secret_access_key,
        request=request,
    )
    await db.commit()
    return await get_storage_settings(db)


@router.post("/storage-settings/test")
async def test_storage_settings(
    _ctx: TenantContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    target = await get_active_target(db)
    return await check_storage_target(target)
