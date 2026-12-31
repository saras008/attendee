from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas.common import ServiceLine
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.office import OfficeResponse
from app.schedules.matrix_schemas import (
    ShiftMatrixCellResponse,
    ShiftMatrixCellUpdate,
    ShiftMatrixGenerateResponse,
    ShiftMatrixPublishResponse,
    ShiftMatrixResponse,
    ShiftMatrixGenerateRequest,
    ShiftMatrixPublishRequest,
    SchedulingPolicy, ShiftExceptionDecision, TeamAssignmentChange,
)
from app.schedules.services import shift_matrix_service, team_workflow

router = APIRouter(prefix="/shift-matrix", tags=["Shift Matrix"])


@router.get("/offices", response_model=list[OfficeResponse])
async def list_scheduling_offices(
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await shift_matrix_service.scheduling_offices(db, ctx)


@router.get("", response_model=ShiftMatrixResponse)
async def get_shift_matrix(
    office_id: UUID,
    week_start: date,
    destination_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=120),
    service_line: ServiceLine | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await shift_matrix_service.get_matrix(
        db, ctx,
        office_id=office_id,
        week_start=week_start,
        destination_id=destination_id,
        search=search,
        service_line=service_line,
        page=page,
        page_size=page_size,
    )


@router.put("/cell", response_model=ShiftMatrixCellResponse)
async def update_shift_matrix_cell(
    payload: ShiftMatrixCellUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await shift_matrix_service.upsert_cell(db, ctx, payload, request=request)
    await db.commit()
    return result


@router.post("/generate", response_model=ShiftMatrixGenerateResponse)
async def generate_shift_matrix_week(
    payload: ShiftMatrixGenerateRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await shift_matrix_service.generate_week(db, ctx, payload, request=request)
    await db.commit()
    return result


@router.post("/publish", response_model=ShiftMatrixPublishResponse)
async def publish_shift_matrix_week(
    payload: ShiftMatrixPublishRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await shift_matrix_service.publish_week(db, ctx, payload, request=request)
    await db.commit()
    return result

@router.get("/policy/{office_id}", response_model=SchedulingPolicy)
async def get_policy(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                     db: AsyncSession = Depends(get_db)):
    office = await team_workflow._hr_office(db, ctx, office_id)
    return SchedulingPolicy.model_validate(office.scheduling_policy)


@router.get("/destinations/{office_id}")
async def get_destinations(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                           db: AsyncSession = Depends(get_db)):
    office = await team_workflow._hr_office(db, ctx, office_id)
    return await shift_matrix_service.scheduling_destinations(db, office)


@router.put("/policy/{office_id}", response_model=SchedulingPolicy)
async def update_policy(office_id: UUID, payload: SchedulingPolicy, request: Request,
                        ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await team_workflow.save_policy(db, ctx, office_id, payload, request)
    await db.commit()
    return result


@router.get("/exceptions/{office_id}")
async def get_exceptions(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                         db: AsyncSession = Depends(get_db)):
    return await team_workflow.exceptions(db, ctx, office_id)


@router.post("/exceptions/{office_id}/{exception_id}")
async def decide_exception(office_id: UUID, exception_id: UUID, payload: ShiftExceptionDecision,
                           request: Request, ctx: TenantContext = Depends(get_tenant_context),
                           db: AsyncSession = Depends(get_db)):
    result = await team_workflow.decide_exception(db, ctx, office_id, exception_id, payload, request)
    await db.commit()
    return result


@router.get("/team/today")
async def get_team_today(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                         db: AsyncSession = Depends(get_db)):
    return await team_workflow.today_team(db, ctx, office_id)


@router.post("/team/change")
async def change_team_assignment(payload: TeamAssignmentChange, request: Request,
                                 ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await team_workflow.change_assignment(db, ctx, payload, request)
    await db.commit()
    return result
