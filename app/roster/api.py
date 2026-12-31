from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.release_features import gate
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.roster import service
from app.roster.schemas import (
    BkoAssignmentCreate,
    BkoAssignmentResponse,
    HandoverOverrideRequest,
    HandoverActionRequest,
    HandoverCardResponse,
    HandoverStatusResponse,
    RosterAssignmentCreate,
    RosterAssignmentResponse,
    RosterPostCreate,
    RosterPostResponse,
)

router = APIRouter(prefix="/roster", tags=["Roster"])


@router.post("/posts", dependencies=[Depends(gate("roster"))], response_model=RosterPostResponse, status_code=201)
async def create_post(payload: RosterPostCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    post = await service.create_post(db, ctx, payload, request)
    await db.commit()
    return post


@router.get("/bko/shifts", dependencies=[Depends(gate("roster"))])
async def bko_shifts(office_id: UUID, duty_date: date, ctx: TenantContext = Depends(get_tenant_context),
                     db: AsyncSession = Depends(get_db)):
    return await service.bko_shifts(db, ctx, office_id, duty_date)


@router.get("/posts", dependencies=[Depends(gate("roster"))], response_model=list[RosterPostResponse])
async def list_posts(
    office_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None, pattern="^(active|inactive|archived)$"),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_posts(db, ctx, office_id=office_id, status=status)


@router.post("/assignments", dependencies=[Depends(gate("roster"))], response_model=RosterAssignmentResponse, status_code=201)
async def create_assignment(payload: RosterAssignmentCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    assignment = await service.create_assignment(db, ctx, payload, request)
    await db.commit()
    return assignment


@router.get("/assignments", dependencies=[Depends(gate("roster"))], response_model=list[RosterAssignmentResponse])
async def list_assignments(
    office_id: UUID | None = Query(default=None),
    post_id: UUID | None = Query(default=None),
    duty_date: date | None = Query(default=None),
    employee_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_assignments(db, ctx, office_id=office_id, post_id=post_id, duty_date=duty_date, employee_id=employee_id)


@router.get("/handovers", response_model=list[HandoverCardResponse])
async def list_handovers(
    team: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.list_handover_cards(db, ctx, team=team)


@router.post("/assignments/{assignment_id}/handover", response_model=HandoverStatusResponse)
async def update_handover(
    assignment_id: UUID, payload: HandoverActionRequest, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    handover = await service.update_handover(db, ctx, assignment_id, payload, request)
    await db.commit()
    return handover


@router.get("/assignments/{assignment_id}/handover", response_model=HandoverStatusResponse | None)
async def get_handover(assignment_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.get_handover_status(db, ctx, assignment_id)


@router.post("/assignments/{assignment_id}/handover/override", response_model=HandoverStatusResponse)
async def override_handover(
    assignment_id: UUID,
    payload: HandoverOverrideRequest,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    handover = await service.override_handover(db, ctx, assignment_id, payload, request)
    await db.commit()
    return handover


@router.post("/bko", dependencies=[Depends(gate("roster"))], response_model=BkoAssignmentResponse, status_code=201)
async def create_bko(payload: BkoAssignmentCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    bko = await service.create_bko(db, ctx, payload, request)
    await db.commit()
    return bko
