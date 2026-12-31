from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.attendance.schemas import (
    AttendancePolicyCreate,
    AttendancePolicyResponse,
    AttendancePolicyUpdate,
    PolicyDraft,
    PolicyPreview,
)
from app.attendance.services import admin_service, policy_versions, policy_workflow as workflow
from app.attendance.services import policy_portal as portal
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


@router.post("/drafts", status_code=201)
async def create_draft(
    payload: PolicyDraft,
    request: Request,
    organization_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org_id = admin_service._target_organization_id(ctx, organization_id)
    result = await policy_versions.create_draft(db, ctx, org_id, payload, request)
    await db.commit()
    return result


@router.get("/versions")
async def version_history(
    code: str = Query(min_length=1, max_length=50),
    organization_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org_id = admin_service._target_organization_id(ctx, organization_id)
    return await policy_versions.history(db, ctx, org_id, code)


@router.post("/preview")
async def preview_policy(
    payload: PolicyPreview,
    organization_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    org_id = admin_service._target_organization_id(ctx, organization_id)
    return await policy_versions.preview(db, ctx, org_id, payload)


@router.get("/catalog")
async def policy_catalog(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await portal.catalog(db, ctx, ctx.organization_id)


@router.post("/impact")
async def policy_impact(payload: PolicyDraft, ctx: TenantContext = Depends(get_tenant_context),
                        db: AsyncSession = Depends(get_db)):
    return await portal.impact(db, ctx, ctx.organization_id, payload)


@router.delete("/drafts/{draft_id}", status_code=204)
async def delete_draft(draft_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                       db: AsyncSession = Depends(get_db)):
    await portal.discard(db, ctx, ctx.organization_id, draft_id, request)
    await db.commit()


@router.delete("/series/{series_id}", status_code=204)
async def delete_series(
    series_id: UUID,
    request: Request,
    reason: str = Query(min_length=1, max_length=500),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await portal.discard_series(db, ctx, ctx.organization_id, series_id, reason, request)
    await db.commit()


@router.get("/assignments")
async def policy_assignments(office_id: UUID, day: date, ctx: TenantContext = Depends(get_tenant_context),
                             db: AsyncSession = Depends(get_db)):
    return await portal.assignments(db, ctx, ctx.organization_id, office_id, day)


@router.post("/simulate")
async def simulate_assignment(payload: portal.Simulation, ctx: TenantContext = Depends(get_tenant_context),
                              db: AsyncSession = Depends(get_db)):
    return await portal.simulate(db, ctx, ctx.organization_id, payload)


@router.get("/versions/{version_id}/review")
async def review_version(version_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                         db: AsyncSession = Depends(get_db)):
    row = await workflow.load(db, ctx, version_id)
    result, _ = await workflow.review(db, ctx, row)
    return result


@router.post("/versions/{version_id}/decision")
async def decide_version(version_id: UUID, payload: workflow.Decision, request: Request,
                         ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await workflow.decide(db, ctx, version_id, payload, request)
    await db.commit()
    return result


def _inbox_category(event: str) -> str:
    # Keep resource IDs, routing and event payloads out of the response.
    prefix = event.partition(":")[0]
    if prefix == "driver-sos":
        return "emergency"
    if prefix in {"driver-duration", "driver-checkout", "driver-holiday", "clarification"}:
        return "attendance"
    if prefix in {"driver-move", "order", "driver-renewed", "driver-renewal"}:
        return "assignment"
    if prefix == "trip":
        return "work"
    if prefix in {"driver-correction", "driver-result", "driver-pic", "driver-ot"}:
        return "approval"
    return "system"


@router.get("/notices")
async def policy_inbox(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    from sqlalchemy import select
    from app.models.entities import PolicyNotice

    rows = await db.scalars(select(PolicyNotice).where(
        PolicyNotice.organization_id == ctx.organization_id, PolicyNotice.user_id == ctx.user.id
    ).order_by(PolicyNotice.created_at.desc()).limit(50))
    return [dict(id=n.id, message=n.message, created_at=n.created_at,
                 category=_inbox_category(n.event)) for n in rows]


@router.get("/export")
async def export_policies(request: Request, kind: str = Query(pattern="^(pdf|list|comparison|audit)$"),
                          version_id: UUID | None = None, previous_id: UUID | None = None,
                          organization_id: UUID | None = None,
                          ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    from app.attendance.services.policy_exports import export
    from app.core.exceptions import ForbiddenError

    if organization_id and organization_id != ctx.organization_id:
        raise ForbiddenError("Pilih organisasi sesi aktif.")
    result = await export(db, ctx, kind, version_id, previous_id, request)
    await db.commit()
    return result
