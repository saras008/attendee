from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.billing.schemas import BillingRunCreateRequest, BillingRunDecisionRequest, BillingRunResponse
from app.billing import service
from app.core.database import get_db
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schemas.common import PaginatedResponse

router = APIRouter(prefix="/billing", tags=["Billing"])


@router.post("/runs", response_model=BillingRunResponse, status_code=201)
async def create_billing_run(
    payload: BillingRunCreateRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    run = await service.create_run(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(run)
    return run


@router.get("/runs", response_model=PaginatedResponse[BillingRunResponse])
async def list_billing_runs(
    pagination: PaginationParams = Depends(),
    office_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    rows, total = await service.list_runs(db, ctx, page=pagination.page, page_size=pagination.page_size, office_id=office_id)
    return PaginatedResponse(items=rows, total=total, page=pagination.page, page_size=pagination.page_size, pages=(total + pagination.page_size - 1) // pagination.page_size)


@router.get("/runs/{run_id}", response_model=BillingRunResponse)
async def get_billing_run(
    run_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.get_run(db, ctx, run_id)


@router.post("/runs/{run_id}/approve", response_model=BillingRunResponse)
async def approve_billing_run(
    run_id: UUID,
    payload: BillingRunDecisionRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    run = await service.decide_run(db, ctx, run_id, approve=True, note=payload.note, request=request)
    await db.commit()
    await db.refresh(run)
    return run


@router.post("/runs/{run_id}/reject", response_model=BillingRunResponse)
async def reject_billing_run(
    run_id: UUID,
    payload: BillingRunDecisionRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    run = await service.decide_run(db, ctx, run_id, approve=False, note=payload.note, request=request)
    await db.commit()
    await db.refresh(run)
    return run


@router.get("/runs/{run_id}/export")
async def export_billing_run(
    run_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    run, csv_text = await service.export_run_csv(db, ctx, run_id, request=request)
    await db.commit()
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="billing-run-{run.id}.csv"'},
    )
