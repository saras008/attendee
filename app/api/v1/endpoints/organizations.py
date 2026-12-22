from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context, require_super_admin
from app.repositories.base import pages
from app.schemas import (
    OrganizationConfigUpdate, OrganizationCreate, OrganizationResponse, OrganizationUpdate,
    PaginatedResponse, StatusUpdate,
)
from app.services import organization_service

router = APIRouter(prefix="/organizations", tags=["Organizations"])


@router.post("", response_model=OrganizationResponse, status_code=status.HTTP_201_CREATED)
async def create_organization(
    payload: OrganizationCreate,
    request: Request,
    ctx: TenantContext = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
):
    org = await organization_service.create(db, ctx, payload, request)
    await db.commit()
    return org


@router.get("", response_model=PaginatedResponse[OrganizationResponse])
async def list_organizations(
    pagination: PaginationParams = Depends(),
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await organization_service.list_items(
        db, ctx, page=pagination.page, page_size=pagination.page_size,
        search=search, status=status_filter,
        sort_by=pagination.sort_by, sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await organization_service.get(db, ctx, organization_id)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update_organization(
    organization_id: UUID,
    payload: OrganizationUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org = await organization_service.update(db, ctx, organization_id, payload, request)
    await db.commit()
    return org


@router.patch("/{organization_id}/status", response_model=OrganizationResponse)
async def update_organization_status(
    organization_id: UUID,
    payload: StatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org = await organization_service.update_status(db, ctx, organization_id, payload.status, request)
    await db.commit()
    return org


@router.patch("/{organization_id}/config", response_model=OrganizationResponse)
async def update_organization_config(
    organization_id: UUID,
    payload: OrganizationConfigUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org = await organization_service.update_config(db, ctx, organization_id, payload, request)
    await db.commit()
    return org
