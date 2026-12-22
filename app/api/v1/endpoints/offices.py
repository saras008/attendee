from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas import OfficeCreate, OfficeResponse, OfficeStatusUpdate, OfficeUpdate, PaginatedResponse
from app.services import office_service

router = APIRouter(prefix="/offices", tags=["Offices"])


@router.post("", response_model=OfficeResponse, status_code=status.HTTP_201_CREATED)
async def create_office(
    payload: OfficeCreate,
    request: Request,
    organization_id: UUID = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    office = await office_service.create(db, ctx, organization_id, payload, request)
    await db.commit()
    return office


@router.get("", response_model=PaginatedResponse[OfficeResponse])
async def list_offices(
    pagination: PaginationParams = Depends(),
    organization_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await office_service.list_items(
        db, ctx, page=pagination.page, page_size=pagination.page_size,
        organization_id=organization_id, search=search, status=status_filter,
        sort_by=pagination.sort_by, sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )


@router.get("/{office_id}", response_model=OfficeResponse)
async def get_office(
    office_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await office_service.get(db, ctx, office_id)


@router.patch("/{office_id}", response_model=OfficeResponse)
async def update_office(
    office_id: UUID,
    payload: OfficeUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    office = await office_service.update(db, ctx, office_id, payload, request)
    await db.commit()
    return office


@router.patch("/{office_id}/status", response_model=OfficeResponse)
async def update_office_status(
    office_id: UUID,
    payload: OfficeStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    office = await office_service.update_status(db, ctx, office_id, payload.status, request)
    await db.commit()
    return office
