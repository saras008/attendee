from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.attendance.schemas import (
    AttendancePolicyCreate,
    AttendancePolicyResponse,
    AttendancePolicyUpdate,
)
from app.attendance.services import admin_service
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/admin/attendance-policies", tags=["Attendance Policies"])


@router.get("", response_model=PaginatedResponse[AttendancePolicyResponse])
async def list_policies(
    pagination: PaginationParams = Depends(),
    organization_id: UUID | None = Query(default=None),
    office_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(active|inactive|archived)$"),
    search: str | None = Query(default=None, max_length=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await admin_service.list_policies(
        db,
        ctx,
        page=pagination.page,
        page_size=pagination.page_size,
        organization_id=organization_id,
        office_id=office_id,
        status=status,
        search=search,
        sort_by=pagination.sort_by,
        sort_dir=pagination.sort_dir,
    )
    return PaginatedResponse(
        items=[AttendancePolicyResponse.model_validate(item) for item in items],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
        pages=(total + pagination.page_size - 1) // pagination.page_size,
    )


@router.post("", response_model=AttendancePolicyResponse, status_code=201)
async def create_policy(
    payload: AttendancePolicyCreate,
    request: Request,
    organization_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    policy = await admin_service.create_policy(
        db, ctx, payload, organization_id=organization_id, request=request
    )
    await db.commit()
    return AttendancePolicyResponse.model_validate(policy)


@router.patch("/{policy_id}", response_model=AttendancePolicyResponse)
async def update_policy(
    policy_id: UUID,
    payload: AttendancePolicyUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    policy = await admin_service.update_policy(db, ctx, policy_id, payload, request=request)
    await db.commit()
    return AttendancePolicyResponse.model_validate(policy)
