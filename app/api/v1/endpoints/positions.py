from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas import (
    PaginatedResponse, PositionCreate, PositionOverviewResponse, PositionResponse,
    PositionStatusUpdate, PositionUpdate,
)
from app.services import position_service

router = APIRouter(prefix="/positions", tags=["Positions"])


@router.post("", response_model=PositionResponse, status_code=status.HTTP_201_CREATED)
async def create_position(
    payload: PositionCreate,
    request: Request,
    organization_id: UUID = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await position_service.create(db, ctx, organization_id, payload, request)
    await db.commit()
    return item


@router.get("", response_model=PaginatedResponse[PositionResponse])
async def list_positions(
    pagination: PaginationParams = Depends(),
    organization_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await position_service.list_items(
        db, ctx, page=pagination.page, page_size=pagination.page_size,
        organization_id=organization_id, search=search, status=status_filter,
        sort_by=pagination.sort_by, sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )


@router.get("/overview", response_model=PositionOverviewResponse)
async def position_overview(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await position_service.overview(db, ctx)


@router.get("/{position_id}", response_model=PositionResponse)
async def get_position(
    position_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await position_service.get(db, ctx, position_id)


@router.patch("/{position_id}", response_model=PositionResponse)
async def update_position(
    position_id: UUID,
    payload: PositionUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await position_service.update(db, ctx, position_id, payload, request)
    await db.commit()
    return item


@router.patch("/{position_id}/status", response_model=PositionResponse)
async def update_position_status(
    position_id: UUID,
    payload: PositionStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await position_service.update_status(db, ctx, position_id, payload.status, request)
    await db.commit()
    return item
