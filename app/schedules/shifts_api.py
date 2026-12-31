from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules import repositories
from app.schedules.schemas import (
    EmployeeShiftAssignmentCreate, EmployeeShiftAssignmentResponse, ShiftCopy, ShiftCreate, ShiftDetailResponse, ShiftListItemResponse, ShiftUpdate,
)
from app.schedules.services import assignment_service, shift_service
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/admin/shifts", tags=["Shifts"])


@router.get("", response_model=PaginatedResponse[ShiftListItemResponse])
async def list_shifts(
    pagination: PaginationParams = Depends(),
    status: str | None = Query(
        default=None,
        pattern="^(all|semua|active|inactive|archived)(,(active|inactive|archived))*$",
    ),
    office_id: UUID | None = Query(default=None),
    search: str | None = Query(default=None, max_length=100),
    organization_id: UUID | None = Query(default=None),
    sort_by: str = Query(
        default="created_at",
        pattern="^(created_at|updated_at|name|code|status|start_time)$",
    ),
    sort_dir: str = Query(default="desc", pattern="^(asc|desc)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await shift_service.list_items(
        db,
        ctx,
        page=pagination.page,
        page_size=pagination.page_size,
        organization_id=organization_id,
        status=status,
        office_id=office_id,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return PaginatedResponse(
        items=[ShiftListItemResponse.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=(total + pagination.page_size - 1) // pagination.page_size,
    )


@router.get("/sites")
async def shift_sites(organization_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                      db: AsyncSession = Depends(get_db)):
    sites = await shift_service.accessible_sites(db, ctx, organization_id)
    return [dict(id=s.id, name=s.name, code=s.code, status=s.status) for s in sites]


@router.get("/review")
async def review_queue(organization_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                       db: AsyncSession = Depends(get_db)):
    return await shift_service.unused_templates(db, ctx, organization_id)


@router.post("/review/{shift_id}", response_model=ShiftListItemResponse)
async def review_template(shift_id: UUID, organization_id: UUID, office_id: UUID, request: Request,
                          ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    shift = await shift_service.resolve_unused(db, ctx, organization_id, shift_id, office_id, request)
    await db.commit()
    return shift


@router.post("/assignments/{employee_id}", response_model=EmployeeShiftAssignmentResponse, status_code=201)
async def assign_shift(employee_id: UUID, payload: EmployeeShiftAssignmentCreate, request: Request,
                       ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    assignment = await assignment_service.create_shift_assignment(db, ctx, employee_id, payload, request)
    await db.commit()
    return assignment


@router.post("/copy")
async def copy_shifts(payload: ShiftCopy, request: Request,
                      ctx: TenantContext = Depends(get_tenant_context),
                      db: AsyncSession = Depends(get_db)):
    result = await shift_service.copy_shifts(db, ctx, payload, request)
    await db.commit()
    return result


@router.get("/{shift_id}", response_model=ShiftDetailResponse)
async def get_shift(
    shift_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    shift = await shift_service.get(db, ctx, shift_id)
    return ShiftDetailResponse.model_validate(shift)


@router.post("", response_model=ShiftListItemResponse, status_code=201)
async def create_shift(
    payload: ShiftCreate,
    request: Request,
    organization_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    shift = await shift_service.create(
        db, ctx, payload, organization_id=organization_id, request=request
    )
    await db.commit()
    shift.assigned_employee_count = 0
    return ShiftListItemResponse.model_validate(shift)


@router.patch("/{shift_id}", response_model=ShiftListItemResponse)
async def update_shift(
    shift_id: UUID,
    payload: ShiftUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    shift = await shift_service.update(db, ctx, shift_id, payload, request=request)
    await db.commit()
    shift.assigned_employee_count = await repositories.attendance_count_for_shift(db, shift.id)
    return ShiftListItemResponse.model_validate(shift)
