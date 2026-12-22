from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.schemas import AttendancePolicyResponse
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules.matrix_schemas import EmployeeCurrentShiftResponse
from app.schedules.schemas import EmployeeScheduleAssignmentResponse
from app.schemas.employee import EmployeeDetailResponse
from app.services import employee_service
from app.self_service import service

router = APIRouter(prefix="/employees/me", tags=["Employee self-service"])


@router.get("", response_model=EmployeeDetailResponse)
async def get_my_profile(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await employee_service.get_self_detail(db, ctx)


@router.get("/schedule/current", response_model=EmployeeScheduleAssignmentResponse)
async def get_my_current_schedule(
    on_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.current_schedule(db, ctx, on_date)


@router.get("/shift/current", response_model=EmployeeCurrentShiftResponse)
async def get_my_current_shift(
    on_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.current_shift(db, ctx, on_date)


@router.get("/policy/effective", response_model=AttendancePolicyResponse)
async def get_my_effective_policy(
    on_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.effective_policy(db, ctx, on_date)
