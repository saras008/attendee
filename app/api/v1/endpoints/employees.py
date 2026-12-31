from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.common import ServiceLine
from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.models.entities import Office
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas import (
    EmployeeCreate, EmployeeDetailResponse, EmployeeOfficeAssign, EmployeeOfficeResponse,
    EmployeeOverviewResponse, EmployeeResponse, EmployeeStatusUpdate, EmployeeUpdate,
    MessageResponse, PaginatedResponse,
)
from app.services import employee_service

router = APIRouter(prefix="/employees", tags=["Employees"])


@router.post("", response_model=EmployeeResponse, status_code=status.HTTP_201_CREATED)
async def create_employee(
    payload: EmployeeCreate,
    request: Request,
    organization_id: UUID = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    employee = await employee_service.create(db, ctx, organization_id, payload, request)
    response = employee_service.response_for_user(employee, ctx)
    await db.commit()
    return response


@router.get("", response_model=PaginatedResponse[EmployeeResponse])
async def list_employees(
    pagination: PaginationParams = Depends(),
    search: str | None = Query(default=None, max_length=100),
    status_filter: str | None = Query(default=None, alias="status", pattern="^(active|inactive)$"),
    department_id: UUID | None = Query(default=None),
    position_id: UUID | None = Query(default=None),
    office_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    service_line: ServiceLine | None = Query(default=None),
    has_account: bool | None = Query(default=None),
    bulk_candidate: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await employee_service.list_items(
        db, ctx, page=pagination.page, page_size=pagination.page_size,
        search=search, status=status_filter, department_id=department_id,
        position_id=position_id, office_id=office_id, organization_id=organization_id,
        service_line=service_line, has_account=has_account, bulk_candidate=bulk_candidate,
        sort_by=pagination.sort_by, sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=items, total=total, page=pagination.page, page_size=pagination.page_size,
        pages=pages(total, pagination.page_size),
    )


@router.get("/overview", response_model=EmployeeOverviewResponse)
async def employee_overview(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await employee_service.overview(db, ctx)


@router.get("/{employee_id}", response_model=EmployeeDetailResponse)
async def get_employee(
    employee_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await employee_service.get_detail(db, ctx, employee_id)


@router.patch("/{employee_id}", response_model=EmployeeResponse)
async def update_employee(
    employee_id: UUID,
    payload: EmployeeUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    employee = await employee_service.update(db, ctx, employee_id, payload, request)
    response = employee_service.response_for_user(employee, ctx)
    await db.commit()
    return response


@router.patch("/{employee_id}/status", response_model=EmployeeResponse)
async def update_employee_status(
    employee_id: UUID,
    payload: EmployeeStatusUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    employee = await employee_service.update_status(
        db, ctx, employee_id, payload.status, payload.employment_status, request
    )
    response = employee_service.response_for_user(employee, ctx)
    await db.commit()
    return response


@router.delete("/{employee_id}", response_model=MessageResponse)
async def delete_employee(
    employee_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await employee_service.soft_delete(db, ctx, employee_id, request)
    await db.commit()
    return MessageResponse(message="Employee soft deleted")


@router.post("/{employee_id}/offices", response_model=EmployeeOfficeResponse, status_code=status.HTTP_201_CREATED)
async def assign_office(
    employee_id: UUID,
    payload: EmployeeOfficeAssign,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    assignment = await employee_service.assign_office(db, ctx, employee_id, payload, request)
    await db.commit()
    office = await db.get(Office, assignment.office_id)
    return EmployeeOfficeResponse(
        office_id=office.id, office_name=office.name, office_code=office.code,
        is_primary=assignment.is_primary,
    )


@router.get("/{employee_id}/offices", response_model=list[EmployeeOfficeResponse])
async def list_employee_offices(
    employee_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await employee_service.list_offices(db, ctx, employee_id)


@router.delete("/{employee_id}/offices/{office_id}", response_model=MessageResponse)
async def remove_employee_office(
    employee_id: UUID,
    office_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await employee_service.remove_office(db, ctx, employee_id, office_id, request)
    await db.commit()
    return MessageResponse(message="Office assignment removed")
