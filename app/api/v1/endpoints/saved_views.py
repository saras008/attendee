from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.saved_views import SavedViewCreate, SavedViewResponse
from app.services import saved_view_service

router = APIRouter(prefix="/saved-views", tags=["Saved Views"])


@router.get("", response_model=list[SavedViewResponse])
async def list_saved_views(
    page_key: str = Query(..., min_length=1, max_length=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await saved_view_service.list_views(db, ctx, page_key)


@router.post("", response_model=SavedViewResponse, status_code=status.HTTP_201_CREATED)
async def create_saved_view(
    payload: SavedViewCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await saved_view_service.create_view(db, ctx, payload, request)
    await db.commit()
    return item


@router.delete("/{view_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_view(
    view_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await saved_view_service.delete_view(db, ctx, view_id, request)
    await db.commit()
    return None
