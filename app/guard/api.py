from collections import Counter
from datetime import date
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.pagination import PaginationParams
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.guard import monitoring, service, weekly_planning
from app.models.entities import Employee, GuardCheckpoint, PatrolRoute, PatrolRouteAssignment, PatrolScan
from app.guard.schemas import (
    CommandNotificationResponse,
    GuardCheckpointCreate,
    GuardCheckpointDraftCreate,
    GuardCheckpointDraftApproval,
    GuardCheckpointUpdate,
    CheckpointLabelRequest,
    PatrolPattern,
    PatrolPatternCopy,
    GuardCheckpointResponse,
    IncidentTriageRequest,
    MyPatrolRouteResponse,
    PatrolRouteAssignmentCreate,
    PatrolReassignment,
    PatrolPostDutyCreate,
    PatrolRouteAssignmentResponse,
    PatrolRouteFinalizeResponse, PatrolRouteFinalizeRequest, PatrolAssignmentProgress,
    PatrolRouteSkipCreate,
    PatrolRouteSkipResponse,
    PatrolRouteCheckpointReplace,
    PatrolRouteCheckpointResponse,
    PatrolRouteCreate,
    PatrolRouteResponse,
    PatrolRouteUpdate,
    PatrolScanListItem,
    PatrolScanRequest,
    PatrolScanResponse,
    PatrolScanReview,
    SecurityScheduleOptionResponse,
    TeamStatusItem,
    TeamAttendanceItem,
    VisitorLogCreate,
    VisitorLogResponse,
    VisitorSiteResponse,
    SosEventActionRequest,
    SosEventRequest,
    SosEventResponse,
)
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas.common import PaginatedResponse
from app.services.media_retention import operational_photo_is_expired
from app.services.audit_service import log_audit
from app.services.attendance_evidence_service import signed_url_for
from app.services.storage_profile_service import get_target_for_profile_id

router = APIRouter(prefix="/guard", tags=["Guard Tour"])


def _route_response(route, count: int = 0) -> PatrolRouteResponse:
    return PatrolRouteResponse(
        id=route.id,
        organization_id=route.organization_id,
        office_id=route.office_id,
        code=route.code,
        name=route.name,
        description=route.description,
        status=route.status,
        checkpoint_count=count,
        created_at=route.created_at,
    )


async def _route_checkpoint_response(db: AsyncSession, row) -> PatrolRouteCheckpointResponse:
    checkpoint = await db.get(GuardCheckpoint, row.checkpoint_id)
    return PatrolRouteCheckpointResponse(
        position=row.position,
        checkpoint=GuardCheckpointResponse(
            id=checkpoint.id,
            organization_id=checkpoint.organization_id,
            office_id=checkpoint.office_id,
            post_id=checkpoint.post_id,
            name=getattr(row, "name", checkpoint.name),
            code=getattr(row, "code", checkpoint.code),
            verification_method=getattr(row, "rules", {}).get("verification_method", checkpoint.verification_method), indoor_reference=getattr(row, "rules", {}).get("indoor_reference", checkpoint.indoor_reference),
            field_draft=checkpoint.field_draft, requires_scan_photo=getattr(row, "rules", {}).get("requires_scan_photo", checkpoint.requires_scan_photo),
            latitude=getattr(row, "rules", {}).get("latitude", checkpoint.latitude),
            longitude=getattr(row, "rules", {}).get("longitude", checkpoint.longitude),
            geofence_radius_meters=getattr(row, "rules", {}).get("geofence_radius_meters", checkpoint.geofence_radius_meters),
            status=checkpoint.status,
            created_at=checkpoint.created_at,
        ),
    )


async def _skip_response(db: AsyncSession, row) -> PatrolRouteSkipResponse:
    assignment = await db.get(PatrolRouteAssignment, row.route_assignment_id)
    point = next((point for point in assignment.checkpoint_snapshot
                  if point["id"] == str(row.checkpoint_id)), None) if assignment else None
    checkpoint = await db.get(GuardCheckpoint, row.checkpoint_id) if point is None else None
    return PatrolRouteSkipResponse(
        id=row.id,
        route_assignment_id=row.route_assignment_id,
        checkpoint_id=row.checkpoint_id,
        checkpoint_name=point["name"] if point else checkpoint.name if checkpoint else "",
        reason=row.reason,
        note=row.note,
        created_at=row.created_at,
    )


@router.post("/routes", response_model=PatrolRouteResponse, status_code=201)
async def create_route(payload: PatrolRouteCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    route = await service.create_route(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(route)
    return _route_response(route)


@router.get("/routes", response_model=list[PatrolRouteResponse])
async def list_routes(office_id: UUID | None = Query(default=None), include_archived: bool = Query(False), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return [_route_response(route, count) for route, count in await service.list_routes(db, ctx, office_id=office_id, include_archived=include_archived)]


@router.get("/routes/me", response_model=MyPatrolRouteResponse)
async def my_route(duty_date: date = Query(...), active: bool = Query(False), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await _mobile_round_response(db, await service.my_route(db, ctx, duty_date=duty_date, active=active))


@router.get("/routes/me/rounds", response_model=list[MyPatrolRouteResponse])
async def my_rounds(duty_date: date = Query(...), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return [await _mobile_round_response(db, row) for row in await service.my_rounds(db, ctx, duty_date=duty_date)]


async def _mobile_round_response(db, details):
    assignment, route, checkpoints, skips, scanned_ids = details
    return MyPatrolRouteResponse(
        assignment_id=assignment.id,
        planned_start=assignment.planned_start, planned_end=assignment.planned_end, finalized_at=assignment.finalized_at,
        route=_route_response(route, len(checkpoints)),
        duty_date=assignment.duty_date,
        checkpoints=[await _route_checkpoint_response(db, row) for row in checkpoints],
        skipped=[await _skip_response(db, row) for row in skips if row.checkpoint_id not in scanned_ids],
        scanned_checkpoint_ids=scanned_ids,
    )


@router.patch("/routes/{route_id}", response_model=PatrolRouteResponse)
async def update_route(route_id: UUID, payload: PatrolRouteUpdate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    route = await service.update_route(db, ctx, route_id, payload, request=request)
    await db.commit()
    await db.refresh(route)
    return _route_response(route)


@router.delete("/routes/{route_id}", response_model=PatrolRouteResponse)
async def archive_route(route_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    route = await service.archive_route(db, ctx, route_id, request=request)
    await db.commit()
    await db.refresh(route)
    return _route_response(route)


@router.put("/routes/{route_id}/checkpoints", response_model=list[PatrolRouteCheckpointResponse])
async def set_route_checkpoints(route_id: UUID, payload: PatrolRouteCheckpointReplace, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await service.set_route_checkpoints(db, ctx, route_id, payload.items, request=request)
    await db.commit()
    return [await _route_checkpoint_response(db, row) for row in rows]


@router.get("/routes/{route_id}/checkpoints", response_model=list[PatrolRouteCheckpointResponse])
async def list_route_checkpoints(route_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await service.list_route_checkpoints(db, ctx, route_id)
    return [await _route_checkpoint_response(db, row) for row in rows]


@router.get("/security-schedule", response_model=list[SecurityScheduleOptionResponse])
async def list_security_schedule(office_id: UUID = Query(...), duty_date: date = Query(...), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await service.list_security_schedule(db, ctx, office_id=office_id, duty_date=duty_date)
    return [SecurityScheduleOptionResponse(
        employee_id=row.employee_id,
        employee_number=row.employee_number,
        full_name=row.full_name,
        position_name=row.position_name,
        shift_id=row.shift_id,
        shift_name=row.shift_name,
        start_time=row.start_time,
        end_time=row.end_time,
    ) for row in rows]


@router.post("/visitors", response_model=VisitorLogResponse, status_code=201)
async def create_visitor(payload: VisitorLogCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_visitor_log(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return item


@router.get("/visitors", response_model=list[VisitorLogResponse])
async def list_visitors(office_id: UUID | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await service.list_visitor_logs(db, ctx, office_id=office_id)
    return await _visitor_list_response(db, ctx, rows)


async def _visitor_list_response(db: AsyncSession, ctx: TenantContext, rows):
    can_record = await service.visitor_can_record(db, ctx)
    return [
        VisitorLogResponse.model_validate(row).model_copy(
            update={"phone": row.phone if can_record else None, "vehicle": row.vehicle if can_record else None, "badge": row.badge if can_record else None},
        )
        for row in rows
    ]


@router.get("/visitors/sites", response_model=list[VisitorSiteResponse])
async def list_visitor_sites(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.visitor_sites(db, ctx)


@router.get("/visitors/page", response_model=PaginatedResponse[VisitorLogResponse])
async def list_visitor_page(
    office_id: UUID,
    status: Literal["active", "history"] = "active",
    search: str | None = Query(default=None, max_length=150),
    on_date: date | None = None,
    pagination: PaginationParams = Depends(),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await service.list_visitor_page(
        db, ctx, office_id=office_id, active=status == "active", search=search,
        on_date=on_date, page=pagination.page, page_size=pagination.page_size,
    )
    size = pagination.page_size
    return PaginatedResponse(
        items=await _visitor_list_response(db, ctx, items),
        total=total, page=pagination.page, page_size=size,
        pages=(total + size - 1) // size,
    )


@router.post("/visitors/{visitor_id}/checkout", response_model=VisitorLogResponse)
async def checkout_visitor(visitor_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.checkout_visitor(db, ctx, visitor_id, request=request)
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/route-assignments", response_model=PatrolRouteAssignmentResponse, status_code=201)
async def create_route_assignment(payload: PatrolRouteAssignmentCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_route_assignment(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return await _assignment_response(db, item)


@router.get("/shift-operations")
async def shift_operations(office_id: UUID, duty_date: date, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.shift_operations(db, ctx, office_id=office_id, duty_date=duty_date)


@router.post("/round-pattern/preview")
async def preview_patrol_pattern(payload: PatrolPattern, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    preview, _ = await service.preview_patrol_pattern(db, ctx, payload)
    return preview


@router.post("/round-pattern/copy")
async def copy_patrol_pattern(payload: PatrolPatternCopy, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await service.copy_patrol_pattern(db, ctx, payload, request=request)
    await db.commit()
    return result


@router.get("/weekly-pattern")
async def get_weekly_pattern(office_id: UUID, shift_id: UUID, as_of: date | None = None, ctx: TenantContext = Depends(get_tenant_context),
                             db: AsyncSession = Depends(get_db)):
    return await weekly_planning.get_pattern(db, ctx, office_id, shift_id, as_of)


@router.get("/weekly-pattern/history")
async def weekly_pattern_history(office_id: UUID, shift_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                                 db: AsyncSession = Depends(get_db)):
    return await weekly_planning.pattern_history(db, ctx, office_id, shift_id)


@router.get("/weekly-planning/summary")
async def weekly_patrol_summary(office_id: UUID, week_start: date, ctx: TenantContext = Depends(get_tenant_context),
                                db: AsyncSession = Depends(get_db)):
    return await weekly_planning.weekly_summary(
        db, ctx, weekly_planning.WeekRequest(office_id=office_id, week_start=week_start),
    )


@router.put("/weekly-pattern")
async def save_weekly_pattern(payload: weekly_planning.PatternEdit, request: Request, office_id: UUID, shift_id: UUID,
                              ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await weekly_planning.save_pattern(db, ctx, office_id, shift_id, payload, request)
    await db.commit()
    return result


@router.post("/weekly-planning/preview")
async def preview_weekly_patrol(payload: weekly_planning.WeekRequest, ctx: TenantContext = Depends(get_tenant_context),
                                db: AsyncSession = Depends(get_db)):
    return await weekly_planning.preview_week(db, ctx, payload)


@router.post("/weekly-planning/apply")
async def apply_weekly_patrol(payload: weekly_planning.WeekApply, request: Request,
                              ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await weekly_planning.apply_week(db, ctx, payload, request)
    await db.commit()
    return result


@router.get("/round-exceptions")
async def patrol_exceptions(duty_date: date, office_id: UUID | None = None, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.patrol_exceptions(db, ctx, office_id=office_id, duty_date=duty_date)


@router.get("/monitoring/rounds")
async def monitoring_rounds(duty_date: date, office_id: UUID | None = None, shift_id: UUID | None = None, client_id: UUID | None = None,
                            ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await monitoring.rounds(db, ctx, client_id=client_id, office_id=office_id, date_from=duty_date, date_to=duty_date, shift_id=None)
    shifts = {row["shift_id"]: row["shift_name"] for row in rows if row["shift_id"]}
    return {"clients": await service.patrol_clients(db, ctx),
            "rounds": [row for row in rows if not shift_id or row["shift_id"] == shift_id],
            "shifts": [{"id": id_, "name": name} for id_, name in shifts.items()]}


@router.get("/monitoring/summary")
async def monitoring_summary(date_from: date, date_to: date, office_id: UUID | None = None, shift_id: UUID | None = None, client_id: UUID | None = None,
                             ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await monitoring.rounds(db, ctx, client_id=client_id, office_id=office_id, date_from=date_from, date_to=date_to, shift_id=shift_id)
    return monitoring.summarize(rows, date_from, date_to)


@router.get("/monitoring/export")
async def monitoring_export(date_from: date, date_to: date, office_id: UUID | None = None, shift_id: UUID | None = None, client_id: UUID | None = None,
                            kind: Literal["rounds", "scans"] = "rounds",
                            ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    if not (ctx.is_super_admin or ctx.roles & monitoring.EXPORT_ROLES):
        raise ForbiddenError("Akses ekspor audit patroli diperlukan.")
    if not 0 <= (date_to - date_from).days < 31:
        raise ValidationError("Pilih periode antara 1 dan 31 hari.")
    if kind == "scans":
        rows, total = await service.list_scans(
            db, ctx, office_id=office_id, date_from=date_from, date_to=date_to, finding_status=None,
            page=1, page_size=10000, duty_basis=True, shift_id=shift_id, include_evidence=False, client_id=client_id,
        )
    else:
        rows = await monitoring.rounds(db, ctx, client_id=client_id, office_id=office_id, date_from=date_from, date_to=date_to, shift_id=shift_id)
        total = len(rows)
    if total > 10000:
        raise ValidationError("Ekspor melebihi 10.000 baris. Persempit periode atau pilih lokasi.")
    return Response(monitoring.audit_csv(rows, scans=kind == "scans"), media_type="text/csv",
                    headers={"Cache-Control": "no-store",
                             "Content-Disposition": f'attachment; filename="patrol-{kind}-{date_from}-{date_to}.csv"'})


@router.post("/post-duties", status_code=201)
async def create_post_duty(payload: PatrolPostDutyCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_post_duty(db, ctx, payload, request=request)
    result = {"id": item.id}
    await db.commit()
    return result


@router.get("/manageable-rounds")
async def manageable_rounds(duty_date: date, ctx: TenantContext = Depends(get_tenant_context),
                            db: AsyncSession = Depends(get_db)):
    return await service.manageable_rounds(db, ctx, duty_date)


@router.get("/route-assignments/{assignment_id}/assignee-options")
async def reassignment_options(assignment_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                               db: AsyncSession = Depends(get_db)):
    return await service.reassignment_options(db, ctx, assignment_id)


@router.patch("/route-assignments/{assignment_id}/assignee", response_model=PatrolRouteAssignmentResponse)
async def reassign_route(assignment_id: UUID, payload: PatrolReassignment, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.reassign_route(db, ctx, assignment_id, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return await _assignment_response(db, item)


async def _assignment_response(db, item):
    route = await db.get(PatrolRoute, item.route_id)
    employee = await db.get(Employee, item.employee_id) if item.employee_id else None
    return PatrolRouteAssignmentResponse(
        id=item.id,
        organization_id=item.organization_id,
        office_id=item.office_id,
        route_id=item.route_id,
        employee_id=item.employee_id,
        route_name=route.name,
        route_code=route.code,
        employee_name=employee.full_name if employee else None,
        employee_number=employee.employee_number if employee else None,
        shift_id=item.shift_id, reassignment_history=item.reassignment_history,
        roster_assignment_id=item.roster_assignment_id,
        checkpoint_total=len(item.checkpoint_snapshot), planned_start=item.planned_start, planned_end=item.planned_end,
        duty_date=item.duty_date,
        created_at=item.created_at,
    )


@router.get("/route-assignments", response_model=list[PatrolRouteAssignmentResponse])
async def list_route_assignments(office_id: UUID | None = Query(default=None), duty_date: date | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.list_route_assignments(db, ctx, office_id=office_id, duty_date=duty_date)


@router.get("/route-assignments/{assignment_id}/progress", response_model=PatrolAssignmentProgress)
async def route_assignment_progress(assignment_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.route_assignment_progress(db, ctx, assignment_id)


@router.post("/route-assignments/{assignment_id}/finalize", response_model=PatrolRouteFinalizeResponse)
async def finalize_route_assignment(assignment_id: UUID, payload: PatrolRouteFinalizeRequest, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    assignment, recorded = await service.finalize_route(db, ctx, assignment_id, payload.preview_token, request=request)
    await db.commit()
    return PatrolRouteFinalizeResponse(
        route_assignment_id=assignment.id,
        recorded_skip_count=len(recorded),
        skipped_checkpoint_ids=[row.checkpoint_id for row in recorded],
    )


@router.post("/route-skips", response_model=PatrolRouteSkipResponse, status_code=201)
async def create_route_skip(payload: PatrolRouteSkipCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_route_skip(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return await _skip_response(db, item)


@router.get("/route-skips", response_model=list[PatrolRouteSkipResponse])
async def list_route_skips(route_assignment_id: UUID = Query(...), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await service.list_route_skips(db, ctx, route_assignment_id=route_assignment_id)
    return [await _skip_response(db, row) for row in rows]


@router.post("/checkpoints", response_model=GuardCheckpointResponse, status_code=201)
async def create_checkpoint(payload: GuardCheckpointCreate, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_checkpoint(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return item


@router.get("/checkpoints", response_model=PaginatedResponse[GuardCheckpointResponse])
async def list_checkpoints(pagination: PaginationParams = Depends(), office_id: UUID | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    items, total = await service.list_checkpoints(db, ctx, office_id=office_id, page=pagination.page, page_size=pagination.page_size)
    return PaginatedResponse(items=items, total=total, page=pagination.page, page_size=pagination.page_size, pages=(total + pagination.page_size - 1) // pagination.page_size)


@router.get("/checkpoints/catalog")
async def checkpoint_catalog(
    office_id: UUID | None = None, search: str | None = Query(None, max_length=150),
    status: Literal["active", "inactive", "draft"] | None = None, pagination: PaginationParams = Depends(),
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    items, total = await service.checkpoint_catalog(db, ctx, office_id=office_id, search=search, status=status,
                                                       page=pagination.page, page_size=pagination.page_size)
    size = pagination.page_size
    return PaginatedResponse(items=items, total=total, page=pagination.page, page_size=size, pages=(total + size - 1) // size)


@router.get("/checkpoints/registration-sites")
async def checkpoint_registration_sites(ctx: TenantContext = Depends(get_tenant_context),
                                        db: AsyncSession = Depends(get_db)):
    return await service.checkpoint_registration_sites(db, ctx)


@router.post("/checkpoints/drafts", response_model=GuardCheckpointResponse, status_code=201)
async def create_checkpoint_draft(payload: GuardCheckpointDraftCreate, request: Request,
                                  ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.create_checkpoint_draft(db, ctx, payload, request)
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/checkpoints/{checkpoint_id}/approve-draft")
async def approve_checkpoint_draft(checkpoint_id: UUID, payload: GuardCheckpointDraftApproval, request: Request, response: Response,
                                   ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item, token = await service.approve_checkpoint_draft(db, ctx, checkpoint_id, payload, request)
    await db.commit()
    await db.refresh(item)
    response.headers["Cache-Control"] = "private, no-store"
    return {"id": item.id, "name": item.name, "code": item.code, "qr_token": token}


@router.get("/checkpoints/{checkpoint_id}/history")
async def checkpoint_history(checkpoint_id: UUID, pagination: PaginationParams = Depends(),
                             ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    items, total = await service.checkpoint_history(db, ctx, checkpoint_id, page=pagination.page, page_size=pagination.page_size)
    return PaginatedResponse(items=items, total=total, page=pagination.page, page_size=pagination.page_size,
                             pages=pages(total, pagination.page_size))


@router.get("/checkpoints/{checkpoint_id}/reference-photo")
async def checkpoint_reference_photo(checkpoint_id: UUID, request: Request,
                                     ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service._managed_checkpoint(db, ctx, checkpoint_id)
    photo = (item.metadata_json or {}).get("reference_photo")
    if not photo:
        raise NotFoundError("Foto referensi tidak tersedia.")
    response = await _checkpoint_photo_response(db, photo)
    await log_audit(db, ctx, action="guard.checkpoint_reference_viewed", resource_type="guard_checkpoint",
                    resource_id=item.id, organization_id=item.organization_id, request=request)
    await db.commit()
    return response


async def _checkpoint_photo_response(db, photo):
    headers = {"Cache-Control": "private, no-store"}
    if photo["backend"] == "local":
        root = Path(get_settings().attendance_evidence_local_dir).resolve()
        path = (root / photo["key"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise NotFoundError("Foto checkpoint tidak tersedia.")
        response = FileResponse(path, media_type=photo["content_type"], headers=headers)
    else:
        profile_id = UUID(photo["profile_id"]) if photo["profile_id"] else None
        target = await get_target_for_profile_id(db, profile_id)
        url = signed_url_for(target, photo["backend"], photo["key"])
        if not url:
            raise NotFoundError("Foto checkpoint tidak tersedia.")
        response = RedirectResponse(url, headers=headers)
    return response


@router.get("/scans/{scan_id}/photo")
async def checkpoint_scan_photo(scan_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context),
                                db: AsyncSession = Depends(get_db)):
    if not (ctx.is_super_admin or ctx.roles & service.COMMAND_ROLES):
        raise ForbiddenError("Akses bukti patroli diperlukan.")
    scan = await db.get(PatrolScan, scan_id)
    if scan is None:
        raise NotFoundError("Foto scan tidak tersedia.")
    ctx.assert_org_access(scan.organization_id)
    await service._get_office(db, ctx, scan.office_id)
    if not scan.photo_storage_key or scan.photo_expired_at or operational_photo_is_expired("patrol", scan.scanned_at):
        raise NotFoundError("Foto scan tidak tersedia atau sudah kedaluwarsa.")
    response = await _checkpoint_photo_response(db, {
        "key": scan.photo_storage_key, "backend": scan.photo_storage_backend,
        "profile_id": str(scan.photo_storage_profile_id) if scan.photo_storage_profile_id else None,
        "content_type": scan.photo_content_type,
    })
    await log_audit(db, ctx, action="guard.patrol_scan_photo_viewed", resource_type="patrol_scan",
                    resource_id=scan.id, organization_id=scan.organization_id, request=request)
    await db.commit()
    return response


@router.get("/checkpoints/{checkpoint_id}/impact")
async def checkpoint_impact(checkpoint_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.checkpoint_impact(db, ctx, checkpoint_id)


@router.patch("/checkpoints/{checkpoint_id}", response_model=GuardCheckpointResponse)
async def update_checkpoint(checkpoint_id: UUID, payload: GuardCheckpointUpdate, request: Request,
                            ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.update_checkpoint(db, ctx, checkpoint_id, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return item


@router.post("/checkpoints/{checkpoint_id}/verify-label")
async def verify_checkpoint_label(checkpoint_id: UUID, payload: CheckpointLabelRequest,
                                  ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await service.verify_checkpoint_label(db, ctx, checkpoint_id, payload.token)


@router.get("/scans", response_model=PaginatedResponse[PatrolScanListItem])
async def list_scans(
    request: Request,
    pagination: PaginationParams = Depends(),
    office_id: UUID | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    duty_basis: bool = False,
    shift_id: UUID | None = None,
    assignment_id: UUID | None = None,
    client_id: UUID | None = None,
    finding_status: Literal["normal", "anomaly", "incident"] | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await service.list_scans(
        db, ctx, office_id=office_id, date_from=date_from, date_to=date_to,
        finding_status=finding_status, page=pagination.page, page_size=pagination.page_size,
        duty_basis=duty_basis, shift_id=shift_id, assignment_id=assignment_id, client_id=client_id,
    )
    signed_orgs = Counter(item["_organization_id"] for item in items if item.get("photo_url"))
    for organization_id, signed_count in signed_orgs.items():
        await log_audit(db, ctx, action="patrol.photo_links_issued", resource_type="patrol_scan",
                        organization_id=organization_id,
                        after={"signed_count": signed_count, "site_id": str(office_id) if office_id else None},
                        request=request)
    if signed_orgs:
        await db.commit()
    return PaginatedResponse(items=items, total=total, page=pagination.page, page_size=pagination.page_size, pages=(total + pagination.page_size - 1) // pagination.page_size)


@router.get("/team-status", response_model=list[TeamStatusItem])
async def get_team_status(
    office_id: UUID | None = Query(default=None),
    duty_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.team_status(db, ctx, office_id=office_id, duty_date=duty_date or date.today())


@router.patch("/incidents/{scan_id}/triage", response_model=IncidentTriageRequest)
async def update_incident_triage(
    scan_id: UUID, payload: IncidentTriageRequest, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    updated = await service.update_incident_triage(db, ctx, scan_id, payload, request)
    await db.commit()
    return updated


@router.get("/team-attendance", response_model=list[TeamAttendanceItem])
async def get_team_attendance(
    duty_date: date,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await service.team_attendance(db, ctx, duty_date=duty_date)


@router.post("/scans", response_model=PatrolScanResponse, status_code=201)
async def scan_checkpoint(payload: PatrolScanRequest, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item, duplicate = await service.scan_checkpoint(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return PatrolScanResponse(
        id=item.id, checkpoint_id=item.checkpoint_id, office_id=item.office_id, employee_id=item.employee_id,
        scan_method=item.scan_method, finding_status=item.finding_status, geofence_status=item.geofence_status,
        distance_meters=item.distance_meters, scanned_at=item.scanned_at, duplicate=duplicate,
        route_assignment_id=item.route_assignment_id, verification_status=item.verification_status,
    )


@router.patch("/scans/{scan_id}/verification")
async def review_scan(scan_id: UUID, payload: PatrolScanReview, request: Request,
                      ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    status = await service.review_checkpoint_scan(db, ctx, scan_id, payload, request=request)
    await db.commit()
    return {"verification_status": status}


def _sos_response(item, duplicate=False):
    return SosEventResponse(
        id=item.id, organization_id=item.organization_id, office_id=item.office_id, employee_id=item.employee_id,
        status=item.status, severity=item.severity, event_type=getattr(item, "event_type", "panic"),
        note=item.note, latitude=item.latitude, longitude=item.longitude, gps_accuracy_meters=item.gps_accuracy_meters,
        triggered_at=item.triggered_at, acknowledged_at=item.acknowledged_at, acknowledged_by=item.acknowledged_by,
        resolved_at=item.resolved_at, resolved_by=item.resolved_by, resolution_note=getattr(item, "resolution_note", None),
        timeline=list((item.metadata_json or {}).get("timeline", [])), duplicate=duplicate,
    )


@router.post("/sos", response_model=SosEventResponse, status_code=201)
async def create_sos(payload: SosEventRequest, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item, duplicate = await service.create_sos(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return _sos_response(item, duplicate=duplicate)


@router.get("/sos", response_model=PaginatedResponse[SosEventResponse])
async def list_sos(pagination: PaginationParams = Depends(), office_id: UUID | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    items, total = await service.list_sos(db, ctx, office_id=office_id, page=pagination.page, page_size=pagination.page_size)
    return PaginatedResponse(items=[_sos_response(i) for i in items], total=total, page=pagination.page, page_size=pagination.page_size, pages=(total + pagination.page_size - 1) // pagination.page_size)


@router.get("/sos/{event_id}", response_model=SosEventResponse)
async def get_sos(event_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.get_sos(db, ctx, event_id)
    return _sos_response(item)


@router.post("/sos/{event_id}/action", response_model=SosEventResponse)
async def transition_sos(event_id: UUID, payload: SosEventActionRequest, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.transition_sos(db, ctx, event_id, payload, request=request)
    await db.commit()
    await db.refresh(item)
    return _sos_response(item)


@router.get("/notifications", response_model=PaginatedResponse[CommandNotificationResponse])
async def list_notifications(pagination: PaginationParams = Depends(), office_id: UUID | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    items, total = await service.list_notifications(db, ctx, office_id=office_id, page=pagination.page, page_size=pagination.page_size)
    return PaginatedResponse(items=items, total=total, page=pagination.page, page_size=pagination.page_size, pages=(total + pagination.page_size - 1) // pagination.page_size)


@router.post("/notifications/{notification_id}/ack", response_model=CommandNotificationResponse)
async def ack_notification(notification_id: UUID, request: Request, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await service.ack_notification(db, ctx, notification_id, request=request)
    await db.commit()
    await db.refresh(item)
    return item
