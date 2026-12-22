from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas import (
    DepartmentCreate, DepartmentOverviewResponse, DepartmentResponse,
    DepartmentStatusUpdate, DepartmentUpdate, PaginatedResponse,
)
from app.services import department_service

router = APIRouter(prefix="/departments", tags=["Departments"])


@router.post("", response_model=DepartmentResponse, status_code=status.HTTP_201_CREATED)
async def create_department(
    payload: DepartmentCreate,
    request: Request,
    organization_id: UUID = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await department_service.create(db, ctx, organization_id, payload, request)
    await db.commit()
    return item


@router.get("", response_model=PaginatedResponse[DepartmentResponse])
async def list_departments(
    pagination: PaginationParams = Depends(),
    organization_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await department_service.list_items(
        db, ctx, page=pagination.page, page_size=pagination.page_size,
        organization_id=organization_id, search=search, status=status_filter,
        sort_by=pagination.sort_by, sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )


@router.get("/overview", response_model=DepartmentOverviewResponse)
async def department_overview(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await department_service.overview(db, ctx)


@router.get("/{department_id}", response_model=DepartmentResponse)
async def get_department(
    department_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await department_service.get(db, ctx, department_id)


@router.patch("/{department_id}", response_model=DepartmentResponse)
async def update_department(
    department_id: UUID,
    payload: DepartmentUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await department_service.update(db, ctx, department_id, payload, request)
    await db.commit()
    return item


@router.patch("/{department_id}/status", response_model=DepartmentResponse)
async def update_department_status(
    department_id: UUID,
    payload: DepartmentStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    item = await department_service.update_status(db, ctx, department_id, payload.status, request)
    await db.commit()
    return item
