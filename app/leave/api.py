from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.leave import service
from app.leave.schemas import (
    CompanyHolidayResponse,
    LeaveBalanceResponse,
    LeaveDecisionRequest,
    LeaveRequestCreate,
    LeaveRequestResponse,
    LeaveTypeResponse,
)
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/leave", tags=["Leave"])


@router.get("/types", response_model=list[LeaveTypeResponse])
async def list_leave_types(ctx: TenantContext = Depends(get_tenant_context)):
    return service.LEAVE_TYPES


@router.get("/balances", response_model=LeaveBalanceResponse)
async def get_balance(
    year: int | None = Query(default=None, ge=2000, le=2100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.get_balance(db, ctx, year)


@router.post("/requests", response_model=LeaveRequestResponse, status_code=201)
async def create_request(
    payload: LeaveRequestCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    leave = await service.create_request(db, ctx, payload, request)
    await db.commit()
    return (await service.request_responses(db, ctx, [leave]))[0]


@router.get("/requests", response_model=list[LeaveRequestResponse])
async def list_requests(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected|cancelled)$"),
    employee_id: UUID | None = Query(default=None),
    offset: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=200),
    review_stage: Literal["supervisor", "hr"] | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    leaves = await service.list_requests(
        db, ctx, status=status, employee_id=employee_id, review_stage=review_stage, offset=offset, limit=limit,
    )
    return await service.request_responses(db, ctx, leaves)


@router.post("/requests/{request_id}/proof-received", response_model=LeaveRequestResponse)
async def receive_sick_proof(
    request_id: UUID,
    request: Request,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    leave = await service.receive_sick_proof(db, ctx, request_id, request)
    result = (await service.request_responses(db, ctx, [leave]))[0]
    await db.commit()
    return result


@router.get("/requests/{request_id}", response_model=LeaveRequestResponse)
async def get_request(request_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    leave = await service.get_request(db, ctx, request_id)
    return (await service.request_responses(db, ctx, [leave]))[0]


@router.post("/requests/{request_id}/cancel", response_model=LeaveRequestResponse)
async def cancel_request(
    request_id: UUID,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    leave = await service.cancel_request(db, ctx, request_id, request)
    await db.commit()
    return (await service.request_responses(db, ctx, [leave]))[0]


@router.post("/requests/{request_id}/approve", response_model=LeaveRequestResponse)
async def approve_request(
    request_id: UUID,
    request: Request,
    payload: LeaveDecisionRequest | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    leave = await service.approve_request(db, ctx, request_id, payload.note if payload else None, request)
    await db.commit()
    return (await service.request_responses(db, ctx, [leave]))[0]


@router.post("/requests/{request_id}/reject", response_model=LeaveRequestResponse)
async def reject_request(
    request_id: UUID,
    request: Request,
    payload: LeaveDecisionRequest | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    leave = await service.reject_request(db, ctx, request_id, payload.note if payload else None, request)
    await db.commit()
    return (await service.request_responses(db, ctx, [leave]))[0]


@router.get("/holidays", response_model=list[CompanyHolidayResponse])
async def list_holidays(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_holidays(db, ctx, start_date=start_date, end_date=end_date)
