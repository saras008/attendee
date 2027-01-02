from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import CleaningActivity, CleaningArea, CleaningAreaAssignment, Employee, RosterAssignment, User

from app.cleaning import area_qr, inventory, oversight, runs, service, shift_board
from app.cleaning.schemas import (
    CleaningActivityResponse,
    CleaningAreaAssignmentCreate,
    CleaningAreaAssignmentResponse,
    CleaningAreaCreate,
    CleaningAreaUpdate,
    ChangePackageMembers, ChangeCleaningAssignment,
    CopyCleaningAssignments,
    CleaningAreaResponse,
    CleaningChecklistSubmission,
    CleaningPhotoSubmission,
    CleaningShiftBoard,
    PublishedAreaAssignmentCreate,
    CleaningDashboardResponse,
    CleaningInspectionCreate,
    CleaningIssueCreate,
    CleaningIssueUpdate,
    CleaningLocationIssueCreate,
    CleaningMaterialNote,
    CleaningReportResponse,
    CleaningReviewPolicy,
)
from app.core.database import get_db
from app.api.v1.pagination import PaginationParams
from app.cleaning import assignment_history, portfolio, standards, templates, week_patterns
from app.cleaning.planning_schemas import ApplyAreaTemplate, PublishStandardVersion, RunWeekPattern, SaveAreaTemplate, SaveWeekPattern, ScheduleStandard
from app.core.exceptions import NotFoundError
from app.services.audit_service import log_audit
from app.services.photo_storage import activity_photo_is_expired, activity_photo_url, local_activity_photo
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/cleaning", tags=["Cleaning Operations"])
router.include_router(area_qr.router)
router.include_router(runs.router)
router.include_router(inventory.router)


async def _activity_response(
    db: AsyncSession, item, *, duplicate: bool = False
) -> CleaningActivityResponse:
    actor = await db.get(User, item.actor_user_id)
    resolver = await db.get(User, item.resolved_by) if item.resolved_by else None
    photo = item.payload.get("photo")
    expired = activity_photo_is_expired(item)
    return CleaningActivityResponse.model_validate(item).model_copy(
        update={
            "duplicate": duplicate,
            "photo_url": await activity_photo_url(db, item),
            "has_photo": isinstance(photo, dict) and not expired,
            "photo_expired": expired,
            "actor_name": actor.full_name if actor else None,
            "handled_by_name": resolver.full_name if resolver else item.payload.get("acknowledged_by_name"),
        }
    )


async def _assignment_responses(
    db: AsyncSession, items: list,
) -> list[CleaningAreaAssignmentResponse]:
    roster_ids = {item.roster_assignment_id for item in items}
    rosters = {
        row.id: row.employee_id
        for row in (
            await db.scalars(
                select(RosterAssignment).where(RosterAssignment.id.in_(roster_ids))
            )
        ).all()
    } if roster_ids else {}
    employee_ids = set(rosters.values()) | {
        item.supervisor_employee_id for item in items if item.supervisor_employee_id
    }
    employees = {
        row.id: row
        for row in (
            await db.scalars(select(Employee).where(Employee.id.in_(employee_ids)))
        ).all()
    } if employee_ids else {}

    responses = []
    for item in items:
        employee_id = rosters.get(item.roster_assignment_id)
        employee = employees.get(employee_id) if employee_id else None
        supervisor = (
            employees.get(item.supervisor_employee_id)
            if item.supervisor_employee_id else None
        )
        responses.append(
            CleaningAreaAssignmentResponse.model_validate(item).model_copy(update={
                "employee_id": employee_id,
                "employee_name": employee.full_name if employee else None,
                "employee_number": employee.employee_number if employee else None,
                "supervisor_name": supervisor.full_name if supervisor else None,
            })
        )
    return responses


@router.get("/areas", response_model=list[CleaningAreaResponse])
async def list_areas(
    include_inactive: bool = False,
    office_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if office_id:
        office = await service._get_office(db, ctx, office_id)
        await standards.activate_due(db, office)
        await db.commit()
    return await service.list_areas(db, ctx, office_id=office_id, include_inactive=include_inactive)


@router.get("/activities/{activity_id}/photo", response_class=FileResponse)
async def cleaning_activity_photo(
    activity_id: UUID, request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activity = await service.get_activity(db, ctx, activity_id)
    photo = local_activity_photo(activity)
    url = await activity_photo_url(db, activity) if photo is None else None
    if photo is None and url is None:
        raise NotFoundError("Cleaning photo not available")
    await log_audit(db, ctx, action="cleaning.photo_accessed", resource_type="cleaning_activity",
                    resource_id=activity.id, organization_id=activity.organization_id,
                    after={"signed_url": url is not None}, request=request)
    await db.commit()
    if url:
        return RedirectResponse(url, headers={"Cache-Control": "private, no-store"})
    path, mime = photo
    return FileResponse(path, media_type=mime, headers={"Cache-Control": "private, no-store"})


@router.post(
    "/areas",
    response_model=CleaningAreaResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_area(
    payload: CleaningAreaCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    area = await service.create_area(db, ctx, payload, request=request)
    await db.commit()
    await db.refresh(area)
    return area


@router.patch("/areas/{area_id}", response_model=CleaningAreaResponse)
async def update_area(
    area_id: UUID, payload: CleaningAreaUpdate, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    area = await service.update_area(db, ctx, area_id, payload, request)
    await db.commit()
    await db.refresh(area)
    return area


@router.get(
    "/area-assignments",
    response_model=list[CleaningAreaAssignmentResponse],
)
async def list_area_assignments(
    office_id: UUID | None = Query(default=None),
    duty_date: date | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items = await service.list_area_assignments(
        db, ctx, office_id=office_id, duty_date=duty_date
    )
    return await _assignment_responses(db, items)


@router.post(
    "/area-assignments",
    response_model=CleaningAreaAssignmentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_area_assignment(
    payload: CleaningAreaAssignmentCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    assignment = await service.create_area_assignment(
        db, ctx, payload, request=request
    )
    await db.commit()
    await db.refresh(assignment)
    return (await _assignment_responses(db, [assignment]))[0]


@router.get("/site-options")
async def cleaning_site_options(
    search: str | None = Query(None, max_length=100), client: str | None = Query(None, max_length=100),
    pagination: PaginationParams = Depends(), ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await portfolio.sites(db, ctx, client=client, search=search,
                                         page=pagination.page, page_size=pagination.page_size)
    return {"items": items, "total": total, "pages": (total + pagination.page_size - 1) // pagination.page_size}


@router.get("/area-templates")
async def cleaning_templates(
    office_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await templates.list_templates(db, ctx, office_id)


@router.post("/area-templates", status_code=201)
async def save_cleaning_template(
    payload: SaveAreaTemplate, request: Request, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await templates.save_template(db, ctx, payload, request)
    await db.commit()
    return result


@router.post("/area-templates/apply")
async def apply_cleaning_template(
    payload: ApplyAreaTemplate, request: Request, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await templates.apply_template(db, ctx, payload, request)
    if payload.preview_token:
        await db.commit()
    return result


@router.get("/area-templates/{template_id}/versions")
async def standard_versions(template_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await standards.catalog(db, ctx, template_id)


@router.post("/area-templates/{template_id}/versions", status_code=201)
async def publish_standard_version(template_id: UUID, payload: PublishStandardVersion, request: Request,
                                   ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await standards.publish(db, ctx, template_id, payload, request)
    await db.commit()
    return result


@router.post("/standards/schedule")
async def schedule_standard(payload: ScheduleStandard, request: Request,
                            ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await standards.schedule(db, ctx, payload, request)
    if payload.preview_token:
        await db.commit()
    return result


@router.get("/standards/site")
async def review_site_standards(office_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    office = await shift_board._office(db, ctx, office_id)
    await standards.activate_due(db, office)
    await db.commit()
    return await standards.site_rollouts(db, office)


@router.get("/week-patterns")
async def cleaning_patterns(
    office_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await week_patterns.options(db, ctx, office_id)


@router.post("/week-patterns", status_code=201)
async def save_cleaning_pattern(
    office_id: UUID, payload: SaveWeekPattern, request: Request, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await week_patterns.save(db, ctx, office_id, payload, request)
    await db.commit()
    return result


@router.patch("/week-patterns/{pattern_id}")
async def update_cleaning_pattern(
    pattern_id: UUID, office_id: UUID, payload: SaveWeekPattern, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    result = await week_patterns.save(db, ctx, office_id, payload, request, pattern_id)
    await db.commit()
    return result


@router.post("/week-patterns/{pattern_id}/run")
async def run_cleaning_pattern(
    pattern_id: UUID, payload: RunWeekPattern, request: Request, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await week_patterns.run(db, ctx, pattern_id, payload, request)
    await db.commit()
    return result


@router.get("/shift-board", response_model=CleaningShiftBoard)
async def get_shift_board(
    office_id: UUID, duty_date: date,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    office = await shift_board._office(db, ctx, office_id)
    await standards.activate_due(db, office)
    await db.commit()
    return await shift_board.board(db, ctx, office_id, duty_date)


@router.post("/shift-board/assignments", response_model=CleaningAreaAssignmentResponse, status_code=201)
async def assign_published_shift(
    payload: PublishedAreaAssignmentCreate, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    assignment = await shift_board.assign_from_shift(db, ctx, payload, request)
    await db.commit()
    await db.refresh(assignment)
    return (await _assignment_responses(db, [assignment]))[0]


@router.patch("/shift-board/assignments/{assignment_id}/members", response_model=CleaningAreaAssignmentResponse)
async def change_package_members(
    assignment_id: UUID, payload: ChangePackageMembers, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    item = await shift_board.change_package_members(db, ctx, assignment_id, payload, request)
    await db.commit()
    await db.refresh(item)
    return (await _assignment_responses(db, [item]))[0]


@router.patch("/shift-board/assignments/{assignment_id}", response_model=CleaningAreaAssignmentResponse)
async def change_board_assignment(
    assignment_id: UUID, payload: ChangeCleaningAssignment, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    assignment = await shift_board.change_assignment(db, ctx, assignment_id, payload, request)
    await db.commit()
    await db.refresh(assignment)
    return (await _assignment_responses(db, [assignment]))[0]


@router.post("/shift-board/copy")
async def copy_board_assignments(
    payload: CopyCleaningAssignments, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    result = await shift_board.copy_assignments(db, ctx, payload, request)
    await db.commit()
    return result


@router.get("/oversight/portfolio")
async def cleaning_portfolio(duty_date: date, client: str | None = Query(None, max_length=100), office_id: UUID | None = None,
                             page: int = Query(1, ge=1), page_size: int = Query(15, ge=1, le=30),
                             ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    result = await oversight.summary(db, ctx, duty_date, client=client, office_id=office_id, page=page, page_size=page_size)
    await db.commit()
    return result


@router.get("/oversight")
async def cleaning_oversight(
    duty_date: date, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await oversight.summary(db, ctx, duty_date)


@router.put("/oversight/{office_id}/policy", response_model=CleaningReviewPolicy)
async def update_review_policy(
    office_id: UUID, payload: CleaningReviewPolicy, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    result = await oversight.update_policy(db, ctx, office_id, payload, request)
    await db.commit()
    return result


@router.get("/dashboard", response_model=CleaningDashboardResponse)
async def cleaning_dashboard(
    duty_date: date,
    prefer_active: bool = False,
    team: bool = False,
    include_unrostered: bool = False,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if prefer_active and not team:
        duty_date = await service.active_duty_date(db, ctx) or duty_date
    return await service.dashboard(db, ctx, duty_date=duty_date, team=team, include_unrostered=include_unrostered)


@router.get("/area-assignments/{assignment_id}/history")
async def cleaning_assignment_history(assignment_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                                      db: AsyncSession = Depends(get_db)):
    return await assignment_history.history(db, ctx, assignment_id)


@router.get(
    "/area-assignments/{assignment_id}/activities",
    response_model=list[CleaningActivityResponse],
)
async def list_assignment_activities(
    assignment_id: UUID,
    request: Request,
    limit: int = Query(default=100, ge=1, le=250),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activities = await service.list_assignment_activities(
        db, ctx, assignment_id, limit=limit, request=request
    )
    await db.commit()
    return [
        await _activity_response(db, activity) for activity in activities
    ]


@router.get("/photos/mine", response_model=list[CleaningActivityResponse])
async def my_cleaning_photos(
    request: Request,
    offset: int = Query(0, ge=0), ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    rows = await db.execute(select(CleaningActivity, CleaningArea.name)
        .join(CleaningAreaAssignment, CleaningAreaAssignment.id == CleaningActivity.area_assignment_id)
        .join(CleaningArea, CleaningArea.id == CleaningAreaAssignment.cleaning_area_id).where(
        CleaningActivity.organization_id == ctx.organization_id,
        CleaningActivity.actor_user_id == ctx.user.id,
        CleaningActivity.payload["photo_phase"].as_string().in_(("before", "after")),
    ).order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc()).offset(offset).limit(25))
    photos = [(await _activity_response(db, item)).model_copy(update={"area_name": name}) for item, name in rows]
    count = sum(bool(photo.photo_url) for photo in photos)
    if count:
        await log_audit(db, ctx, action="cleaning.photo_links_issued", resource_type="cleaning_activity",
                        after={"signed_count": count}, request=request)
        await db.commit()
    return photos


@router.post("/photos", response_model=CleaningActivityResponse, status_code=201)
async def submit_cleaning_photo(
    payload: CleaningPhotoSubmission, request: Request,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    activity, duplicate = await service.submit_photo(db, ctx, payload, request)
    result = await _activity_response(db, activity, duplicate=duplicate)
    await db.commit()
    return result


@router.post(
    "/checklists",
    response_model=CleaningActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_checklist(
    payload: CleaningChecklistSubmission,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activity, duplicate = await service.submit_checklist(
        db, ctx, payload, request=request
    )
    await db.commit()
    await db.refresh(activity)
    return await _activity_response(db, activity, duplicate=duplicate)


@router.post(
    "/material-notes",
    response_model=CleaningActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_material_note(
    payload: CleaningMaterialNote,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activity, duplicate = await service.submit_material_note(
        db, ctx, payload, request=request
    )
    await db.commit()
    await db.refresh(activity)
    return await _activity_response(db, activity, duplicate=duplicate)


@router.post(
    "/issues",
    response_model=CleaningActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def report_issue(
    payload: CleaningIssueCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activity, duplicate = await service.report_issue(
        db, ctx, payload, request=request
    )
    await db.commit()
    await db.refresh(activity)
    return await _activity_response(db, activity, duplicate=duplicate)


@router.post("/location-issues", status_code=status.HTTP_201_CREATED)
async def report_location_issue(
    payload: CleaningLocationIssueCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
) -> dict[str, UUID]:
    report_id = await service.report_location_issue(db, ctx, payload, request)
    await db.commit()
    return {"id": report_id}


@router.patch("/issues/{issue_id}", response_model=CleaningActivityResponse)
async def update_issue(
    issue_id: UUID,
    payload: CleaningIssueUpdate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    issue = await service.update_issue(db, ctx, issue_id, payload, request=request)
    await db.commit()
    await db.refresh(issue)
    return await _activity_response(db, issue)


@router.post(
    "/inspections",
    response_model=CleaningActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def submit_inspection(
    payload: CleaningInspectionCreate,
    request: Request,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    activity, duplicate = await service.submit_inspection(
        db, ctx, payload, request=request
    )
    await db.commit()
    await db.refresh(activity)
    return await _activity_response(db, activity, duplicate=duplicate)


@router.get("/reports/summary", response_model=CleaningReportResponse)
async def cleaning_report(
    date_from: date,
    date_to: date,
    request: Request,
    office_id: UUID | None = Query(default=None),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    result = await service.report(
        db,
        ctx,
        date_from=date_from,
        date_to=date_to,
        office_id=office_id,
        request=request,
    )
    await db.commit()
    return result
