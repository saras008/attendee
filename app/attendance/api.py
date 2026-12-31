from datetime import date, datetime, timezone
from typing import Literal
from uuid import UUID


from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import require_attendance_session
from app.attendance import exception_patterns, repositories
from app.attendance.services import sync_queue
from app.attendance.schemas import (
    DutyMatrixRow,
    CheckoutCorrection,
    EmergencyAttendance,
    AttendanceApprovalResponse,
    AttendanceBreakResponse,
    AttendanceLocationAudit,
    AttendanceLocationReview,
    AttendanceOverviewResponse,
    AttendanceRecordResponse,
    AttendanceReviewRequest,
    AttendanceSessionCreate,
    AttendanceSessionResponse,
    AttendanceSubmitResponse,
    AttendanceSummaryResponse,
    BiometricEvidenceResponse,
    BreakEndRequest,
    BreakStartRequest,
    CheckInRequest,
    CheckOutRequest,
    GeofenceEvidenceResponse,
    SyncBatchRequest,
    SyncBatchResponse,
)
from app.attendance.services import emergency, approval_service, attendance_engine, break_service, reporting_service, session_service, sync_service
from app.attendance.services.attendance_engine import SubmissionResult
from app.biometrics.services._common import require_self_employee
from app.biometrics.services.pipeline import FaceProcessingPipeline, get_face_pipeline
from app.core.config import get_settings
from app.models.entities import AttendanceApproval, AttendanceEvent, AttendanceRecord, Office, Shift, User
from app.core.database import get_db
from app.core.timezones import local_today
from app.models.entities import AttendanceCorrectionRequest, Organization, RosterAssignment, RosterPost
from app.core.rate_limit import enforce_rate_limit
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.permissions.context import EMPLOYEE_READ_ROLES, TenantContext
from app.core.exceptions import ForbiddenError, ValidationError
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas.common import ServiceLine, PaginatedResponse

router = APIRouter(prefix="/attendance", tags=["Attendance"])


def _location_review(event: AttendanceEvent) -> AttendanceLocationReview:
    metadata = event.metadata_json or {}
    geo = event.geofence_result or {}
    return AttendanceLocationReview(
        event_type=event.event_type, attempted_at=event.event_timestamp,
        distance_meters=geo.get("distance_meters"), allowed_radius_meters=geo.get("allowed_radius_meters"),
        gps_accuracy_meters=event.gps_accuracy_meters,
        employee_reason=metadata.get("outside_geofence_reason"),
        policy_action=metadata.get("outside_geofence_action"),
        decision=metadata.get("review_decision") or (
            "rejected" if metadata.get("attendance_status") == "rejected" else None
        ),
    )


async def _record_responses(
    db: AsyncSession, records: list,
) -> list[AttendanceRecordResponse]:
    """Attach the exception codes that explain why a record needs review."""
    record_ids = [record.id for record in records]
    codes = await approval_service.review_codes(db, records)
    for flags in codes.values():
        flags.discard("missing_check_out")
    # Older check-ins persisted missing_check_out even before the shift ended.
    now = datetime.now(timezone.utc)
    for record in records:
        if (record.actual_check_in and not record.actual_check_out
                and record.attendance_status not in {"rejected", "cancelled"}
                and now > attendance_engine.checkout_deadline(record)):
            codes[record.id].add("missing_check_out")
    office_ids = {record.office_id for record in records}
    offices = {
        (row.organization_id, row.id): row for row in await db.execute(
            select(Office.organization_id, Office.id, Office.name, Office.timezone,
                   Organization.name.label("organization_name")).join(
                Organization, Organization.id == Office.organization_id
            ).where(Office.id.in_(office_ids))
        )
    } if office_ids else {}
    duty_ids = {row.roster_assignment_id for row in records if row.roster_assignment_id}
    duties = {
        (row.organization_id, row.office_id, row.employee_id, row.id): row
        for row in await db.execute(
            select(RosterAssignment.organization_id, RosterAssignment.office_id,
                   RosterAssignment.employee_id, RosterAssignment.id, RosterAssignment.service_line,
                   RosterPost.name).join(RosterPost, RosterPost.id == RosterAssignment.post_id).where(
                RosterAssignment.id.in_(duty_ids),
                RosterPost.organization_id == RosterAssignment.organization_id,
                RosterPost.office_id == RosterAssignment.office_id,
            )
        )
    } if duty_ids else {}
    location_reviews = {}
    decisions = {}
    if record_ids:
        events = await db.scalars(
            select(AttendanceEvent).join(
                AttendanceRecord, AttendanceRecord.id == AttendanceEvent.attendance_record_id
            ).where(
                AttendanceEvent.organization_id == AttendanceRecord.organization_id,
                AttendanceEvent.employee_id == AttendanceRecord.employee_id,
                AttendanceEvent.attendance_record_id.in_(record_ids),
                AttendanceEvent.geofence_status.in_(("outside", "poor_accuracy", "manual_review")),
            ).distinct(AttendanceEvent.attendance_record_id).order_by(
                AttendanceEvent.attendance_record_id, AttendanceEvent.event_timestamp.desc(), AttendanceEvent.created_at.desc(),
            )
        )
        for event in events:
            location_reviews[event.attendance_record_id] = _location_review(event)
        approvals = await db.scalars(
            select(AttendanceApproval).join(
                AttendanceRecord, AttendanceRecord.id == AttendanceApproval.attendance_record_id
            ).where(
                AttendanceApproval.organization_id == AttendanceRecord.organization_id,
                AttendanceApproval.attendance_record_id.in_(record_ids),
            )
            .distinct(AttendanceApproval.attendance_record_id).order_by(
                AttendanceApproval.attendance_record_id, AttendanceApproval.created_at.desc(), AttendanceApproval.id.desc(),
            )
        )
        decisions = {approval.attendance_record_id: approval for approval in approvals}
    shift_ids = {record.shift_id for record in records if record.shift_id}
    shift_names = dict((await db.execute(
        select(Shift.id, Shift.name).where(Shift.id.in_(shift_ids))
    )).all()) if shift_ids else {}
    responses = []
    for record in records:
        office = offices.get((record.organization_id, record.office_id))
        duty = duties.get((record.organization_id, record.office_id, record.employee_id, record.roster_assignment_id))
        responses.append(AttendanceRecordResponse.model_validate(record).model_copy(
            update={
                "review_version": approval_service.review_version(record),
                "checkout_deadline": attendance_engine.checkout_deadline(record)
                if record.actual_check_in and not record.actual_check_out else None,
                "exception_codes": sorted(codes[record.id]),
                "shift_name": shift_names.get(record.shift_id),
                "office_name": office.name if office else None,
                "organization_name": office.organization_name if office else None,
                "service_line": record.service_line_at_entry or (duty.service_line if duty else None),
                "post_name": duty.name if duty else None,
                "office_timezone": office.timezone if office else None,
                "location_review": location_reviews.get(record.id),
                "latest_review_decision": decisions[record.id].decision if record.id in decisions else None,
                "latest_review_comments": decisions[record.id].comments if record.id in decisions else None,
                "latest_review_at": decisions[record.id].created_at if record.id in decisions else None,
            }
        ))
    return responses


async def _limit(ctx: TenantContext, action: str) -> None:
    settings = get_settings()
    await enforce_rate_limit(
        f"ratelimit:attendance:{action}:{ctx.user.id}",
        settings.attendance_rate_limit_max,
        settings.attendance_rate_limit_window_seconds,
        fail_closed=True,
    )


def _submit_response(result: SubmissionResult) -> AttendanceSubmitResponse:
    geo = result.geofence
    bio = result.biometric
    calc = result.calculation
    return AttendanceSubmitResponse(
        attendance_id=result.record.id if result.record else None,
        event_id=result.event.id if result.event else None,
        attendance_status=result.attendance_status,
        approval_status=result.approval_status,
        geofence=GeofenceEvidenceResponse(
            status=geo.status,
            distance_meters=geo.distance_meters,
            allowed_radius_meters=geo.allowed_radius_meters,
            gps_accuracy_meters=geo.gps_accuracy_meters,
            reason=geo.reason,
        ),
        biometric=BiometricEvidenceResponse(
            status=bio.status,
            verification_id=bio.verification_id,
            rejection_reason=bio.rejection_reason,
            liveness_status=bio.liveness_status,
        ),
        late_minutes=calc.late_minutes,
        early_departure_minutes=calc.early_departure_minutes,
        overtime_minutes=calc.overtime_minutes,
        actual_work_minutes=calc.actual_work_minutes,
        exceptions=list(result.exceptions),
        duplicate=result.duplicate,
    )


def _record_filters(
    attendance_status: str | None = Query(default=None, max_length=40),
    office_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    all_organizations: bool = Query(default=False),
    service_line: ServiceLine | None = Query(default=None),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    duration_exception: Literal["early_departure", "work_shortfall"] | None = None,
    exception_code: str | None = Query(None, max_length=60),
    primary_only: bool = False,
    rejected_activity: bool = False,
    search: str | None = Query(default=None, max_length=120),
    shift_search: str | None = Query(default=None, max_length=120),
) -> dict:
    return dict(
        attendance_status=attendance_status,
        office_id=office_id,
        organization_id=organization_id,
        all_organizations=all_organizations,
        service_line=service_line,
        date_from=date_from,
        date_to=date_to,
        duration_exception=duration_exception,
        exception_code=exception_code,
        primary_only=primary_only,
        rejected_activity=rejected_activity,
        search=search.strip() if search else None,
        shift_search=shift_search.strip() if shift_search else None,
    )


@router.get("/records", response_model=PaginatedResponse[AttendanceRecordResponse])
async def list_attendance_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    sort_by: Literal["attendance_date", "employee_name", "actual_check_in", "actual_check_out", "actual_work_minutes"] = "attendance_date",
    sort_order: Literal["asc", "desc"] = "desc",
    filters: dict = Depends(_record_filters),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await repositories.list_records(
        db,
        ctx,
        page=page,
        page_size=page_size,
        sort_by=sort_by, sort_order=sort_order,
        **filters,
    )
    return PaginatedResponse(
        items=await _record_responses(db, items),
        total=total,
        page=page,
        page_size=page_size,
        pages=pages(total, page_size),
    )


@router.get("/matrix", response_model=PaginatedResponse[DutyMatrixRow])
async def duty_matrix(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=25),
    filters: dict = Depends(_record_filters),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if ctx.is_client_viewer or not ctx.roles & EMPLOYEE_READ_ROLES:
        raise ForbiddenError("Tidak dapat melihat matriks kehadiran.")
    start, end = filters["date_from"], filters["date_to"]
    if not start or not end or start > end or (start.year, start.month) != (end.year, end.month):
        raise ValidationError("Pilih rentang tanggal dalam satu bulan bertugas.")
    if filters["rejected_activity"]:
        raise ValidationError("Gunakan daftar untuk aktivitas ditolak berdasarkan waktu kejadian.")
    filters["primary_only"] = True
    records, total = await repositories.list_records(
        db, ctx, page=page, page_size=page_size, page_by_employee=True, **filters
    )
    grouped: dict[UUID, DutyMatrixRow] = {}
    for record in await _record_responses(db, records):
        if record.employee_id not in grouped:
            grouped[record.employee_id] = DutyMatrixRow(
                employee_id=record.employee_id, employee_name=record.employee_name,
                employee_number=record.employee_number, records=[],
            )
        grouped[record.employee_id].records.append(record)
    return PaginatedResponse(items=list(grouped.values()), total=total, page=page,
                             page_size=page_size, pages=pages(total, page_size))


@router.get("/overview", response_model=AttendanceOverviewResponse)
async def attendance_overview(
    date_from: date = Query(...),
    date_to: date = Query(...),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await reporting_service.attendance_overview(db, ctx, date_from=date_from, date_to=date_to)


@router.get("/records/me", response_model=PaginatedResponse[AttendanceRecordResponse])
async def list_my_attendance_records(
    active_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    date_from: date | None = None,
    date_to: date | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    if active_only:
        employee = await require_self_employee(db, ctx)
        org = await db.get(Organization, ctx.organization_id)
        active = await repositories.get_open_record(db, ctx.organization_id, employee.id, on_date=local_today(org.timezone))
        total = int(active is not None)
        return PaginatedResponse(
            items=await _record_responses(db, [active] if active and page == 1 else []),
            total=total, page=page, page_size=page_size, pages=pages(total, page_size),
        )
    items, total = await repositories.list_records(
        db, ctx, page=page, page_size=page_size, date_from=date_from,
        date_to=date_to, own_only=True,
    )
    return PaginatedResponse(
        items=await _record_responses(db, items),
        total=total, page=page, page_size=page_size, pages=pages(total, page_size),
    )


@router.get("/records/{record_id}", response_model=AttendanceRecordResponse)
async def get_attendance_record(record_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    record = await repositories.get_record(db, ctx, record_id)
    return (await _record_responses(db, [record]))[0]


@router.get("/records/{record_id}/timeline")
async def record_timeline(
    record_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    if ctx.is_client_viewer or not ctx.roles & EMPLOYEE_READ_ROLES:
        raise ForbiddenError("Akses riwayat kehadiran ditolak.")
    record = await repositories.get_record(db, ctx, record_id)
    events = await db.execute(
        select(AttendanceEvent.id, AttendanceEvent.event_timestamp.label("at"),
               AttendanceEvent.event_type.label("kind"), AttendanceEvent.source, AttendanceEvent.sync_status.label("status"))
        .where(AttendanceEvent.organization_id == record.organization_id,
               AttendanceEvent.employee_id == record.employee_id,
               AttendanceEvent.attendance_record_id == record.id)
        .order_by(AttendanceEvent.event_timestamp, AttendanceEvent.id)
    )
    correction = AttendanceCorrectionRequest
    corrections = await db.execute(
        select(correction.id, correction.created_at, correction.approval_status)
        .where(correction.organization_id == record.organization_id,
               correction.employee_id == record.employee_id,
               correction.attendance_record_id == record.id)
        .order_by(correction.created_at, correction.id)
    )
    return {"events": events.mappings().all(), "corrections": corrections.mappings().all()}


@router.get("/records/{record_id}/attempts", response_model=list[AttendanceRecordResponse])
async def list_record_attempts(record_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    record = await repositories.get_record(db, ctx, record_id)
    if record.attendance_date is None:
        return []
    attempts = (await db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.organization_id == record.organization_id,
        AttendanceRecord.employee_id == record.employee_id,
        AttendanceRecord.office_id == record.office_id,
        AttendanceRecord.attendance_date == record.attendance_date,
        AttendanceRecord.roster_assignment_id == record.roster_assignment_id,
        AttendanceRecord.attendance_status == "rejected",
        AttendanceRecord.id != record.id,
    ).order_by(AttendanceRecord.received_at.desc(), AttendanceRecord.id.desc())
        .limit(50)
        .options(selectinload(AttendanceRecord.employee))
    )).all()
    return await _record_responses(db, attempts)


@router.get("/approvals/pending", response_model=PaginatedResponse[AttendanceRecordResponse])
async def list_pending_attendance_approvals(
    record_id: UUID | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await approval_service.pending_approvals(db, ctx, page=page, page_size=page_size, record_id=record_id)
    responses = await _record_responses(db, items)
    from app.models.entities import PhotoReview
    proofs = set(await db.scalars(select(PhotoReview.record_id).where(
        PhotoReview.organization_id == ctx.organization_id, PhotoReview.status == "hr",
        PhotoReview.record_id.in_([row.id for row in items]),
    ))) if items else set()
    for row, response in zip(items, responses):
        response.requires_hr, response.can_decide = approval_service.review_permissions(
            ctx, row, response.exception_codes, manual_proof=row.id in proofs,
        )
        response.clarification = (row.verification_metadata or {}).get("review_clarification")
        details = (row.verification_metadata or {}).get("emergency_request")
        if details:
            response.emergency_review = {
                **{k: details[k] for k in ("reason", "evidence", "event_time", "event_type", "identity_check")},
                "submitted_by_me": details["submitted_by"] == str(ctx.user.id),
            }
    return PaginatedResponse(
        items=responses,
        total=total,
        page=page,
        page_size=page_size,
        pages=pages(total, page_size),
    )


@router.get("/records/{record_id}/location-audit", response_model=AttendanceLocationAudit)
async def attendance_location_audit(
    record_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    ctx = approval_service.local_context(ctx)
    record = await repositories.get_record(db, ctx, record_id)
    if record.employee_id != ctx.employee_id and not repositories.can_read_all(ctx):
        await approval_service._assert_reviewer_access(db, ctx, record)
    events = await db.scalars(select(AttendanceEvent).where(
        AttendanceEvent.organization_id == record.organization_id,
        AttendanceEvent.attendance_record_id == record.id,
        AttendanceEvent.geofence_status.in_(("outside", "poor_accuracy", "manual_review")),
    ).order_by(AttendanceEvent.event_timestamp.desc(), AttendanceEvent.id.desc()).limit(100))
    decisions = await reporting_service.approval_history(db, ctx, attendance_id=record.id)
    reviewer_ids = {decision.approver_user_id for decision in decisions}
    names = dict((await db.execute(
        select(User.id, User.full_name).where(User.id.in_(reviewer_ids))
    )).all()) if reviewer_ids else {}
    return {"attempts": [_location_review(event) for event in events], "decisions": [
        AttendanceApprovalResponse.model_validate(decision).model_copy(
            update={"approver_name": names.get(decision.approver_user_id)},
        ) for decision in decisions
    ]}


@router.get("/emergencies/assignments")
async def current_emergency_assignments(ctx: TenantContext = Depends(get_tenant_context),
                                        db: AsyncSession = Depends(get_db)):
    return await emergency.current_assignments(db, ctx)


@router.post("/emergencies", status_code=201)
async def submit_emergency(payload: EmergencyAttendance, ctx: TenantContext = Depends(get_tenant_context),
                           db: AsyncSession = Depends(get_db)):
    record_id = await emergency.submit(db, ctx, payload)
    await db.commit()
    return {"attendance_id": record_id}


@router.get("/records/{record_id}/emergency")
async def emergency_evidence(record_id: UUID, ctx: TenantContext = Depends(get_tenant_context),
                             db: AsyncSession = Depends(get_db)):
    ctx = approval_service.reviewer_context(ctx)
    record = await repositories.get_record(db, ctx, record_id)
    await approval_service._assert_reviewer_access(db, ctx, record)
    return (record.verification_metadata or {}).get("emergency_request")


@router.post("/records/{record_id}/checkout-corrections", status_code=201)
async def request_checkout_correction(
    record_id: UUID, payload: CheckoutCorrection,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    item = await approval_service.create_correction(
        db, ctx, attendance_id=record_id, reason=payload.reason, evidence=payload.evidence,
        requested_change={"actual_check_out": payload.actual_check_out.astimezone(timezone.utc).isoformat()},
    )
    result = {"id": item.id, "status": item.approval_status}
    await db.commit()
    return result


@router.get("/records/{record_id}/checkout-corrections")
async def pending_checkout_corrections(
    record_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await approval_service.pending_checkout_corrections(db, ctx, record_id)


@router.post("/checkout-corrections/{correction_id}/review")
async def review_checkout_correction(
    correction_id: UUID, payload: AttendanceReviewRequest,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    item = await approval_service.review_correction(
        db, ctx, correction_id=correction_id, checkout_only=True, approve=payload.decision == "approve", comments=payload.comments,
    )
    result = {"id": item.id, "status": item.approval_status}
    await db.commit()
    return result


@router.post("/records/{record_id}/review", response_model=AttendanceRecordResponse)
async def review_attendance_record(
    record_id: UUID,
    payload: AttendanceReviewRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    record = await approval_service.review_record(
        db,
        ctx,
        record_id=record_id,
        expected_version=payload.review_version,
        approve=payload.decision == "approve",
        comments=payload.comments,
    )
    await db.commit()
    return (await _record_responses(db, [record]))[0]


@router.get("/summary", response_model=AttendanceSummaryResponse)
async def my_attendance_summary(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    employee = await require_self_employee(db, ctx)
    return AttendanceSummaryResponse(**await repositories.record_summary(db, ctx, employee_id=employee.id))


@router.post(
    "/sessions",
    dependencies=[Depends(require_attendance_session)],
    response_model=AttendanceSessionResponse,
    status_code=201,
    responses=RATE_LIMITED_RESPONSES,
)
async def create_attendance_session(
    request: Request,
    payload: AttendanceSessionCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    if payload.event_type == "check_in":
        from app.services.mobile_updates import decision
        from fastapi import HTTPException
        policy = await decision(db, ctx.user, request.state.session_scope[2])
        if "check_in_session" in policy["restricted_operations"]:
            raise HTTPException(426, "mobile_update_required")
    await _limit(ctx, "session")
    session, details = await session_service.create_session(
        db, ctx, payload, pipeline, binding_id=request.state.session_scope[2]
    )
    await db.commit()
    return AttendanceSessionResponse(
        id=session.id,
        employee_id=session.employee_id,
        office_id=session.office_id,
        event_type=session.event_type,
        status=session.status,
        **details,
    )


@router.delete("/sessions/{session_id}", dependencies=[Depends(require_attendance_session)], status_code=204, response_class=Response)
async def cancel_attendance_session(session_id: UUID, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    await session_service.cancel_employee_session(db, ctx, session_id)
    await db.commit()
    return Response(status_code=204)


@router.post("/check-in", dependencies=[Depends(require_attendance_session)], response_model=AttendanceSubmitResponse, responses=RATE_LIMITED_RESPONSES)
async def check_in(
    payload: CheckInRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    await _limit(ctx, "submit")
    try:
        result = await attendance_engine.check_in(db, ctx, payload, pipeline)
    except ValidationError as exc:
        if exc.code == "attendance_location_retry":
            await exception_patterns.observe_retry(db, ctx, payload, "check_in")
        raise
    await db.commit()
    return _submit_response(result)


@router.post("/check-out", dependencies=[Depends(require_attendance_session)], response_model=AttendanceSubmitResponse, responses=RATE_LIMITED_RESPONSES)
async def check_out(
    payload: CheckOutRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    await _limit(ctx, "submit")
    try:
        result = await attendance_engine.check_out(db, ctx, payload, pipeline)
    except ValidationError as exc:
        if exc.code == "attendance_location_retry":
            await exception_patterns.observe_retry(db, ctx, payload, "check_out")
        raise
    await db.commit()
    return _submit_response(result)


@router.get("/breaks", response_model=list[AttendanceBreakResponse])
async def list_breaks(attendance_id: UUID | None = Query(default=None), ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await break_service.list_breaks(db, ctx, attendance_id=attendance_id)


@router.post("/breaks/start", dependencies=[Depends(require_attendance_session)], response_model=AttendanceBreakResponse, status_code=201)
async def start_break(payload: BreakStartRequest, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await break_service.start_break(db, ctx, attendance_id=payload.attendance_id, idempotency_key=payload.idempotency_key)
    await db.commit()
    return item


@router.post("/breaks/end", dependencies=[Depends(require_attendance_session)], response_model=AttendanceBreakResponse)
async def end_break(payload: BreakEndRequest, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    item = await break_service.end_break(db, ctx, break_id=payload.break_id, idempotency_key=payload.idempotency_key)
    await db.commit()
    return item


@router.post("/sync/batches", dependencies=[Depends(require_attendance_session)], response_model=SyncBatchResponse, responses=RATE_LIMITED_RESPONSES)
async def submit_sync_batch(
    request: Request,
    payload: SyncBatchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    await _limit(ctx, "sync")
    batch = await sync_service.sync_batch(
        db, ctx, payload, pipeline, binding_id=request.state.session_scope[2]
    )
    # Snapshot the scoped result before commit expires ORM state. Historical
    # batches without saved results still need the event reconstruction path.
    if batch.item_results is None:
        response = await _batch_response(db, ctx, payload.batch_id)
    else:
        response = _serialize_batch(batch, batch.item_results)
    await db.commit()
    return response


@router.get("/sync/batches/{batch_id}", response_model=SyncBatchResponse)
async def get_sync_batch(batch_id: str, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await _batch_response(db, ctx, batch_id)


async def _batch_response(db: AsyncSession, ctx: TenantContext, batch_id: str) -> SyncBatchResponse:
    batch, results = await sync_service.results_for_batch(db, ctx, batch_id)
    return _serialize_batch(batch, results)


def _serialize_batch(batch, results) -> SyncBatchResponse:
    return SyncBatchResponse(
        id=batch.id,
        batch_id=batch.batch_id,
        employee_id=batch.employee_id,
        received_at=batch.received_at,
        processing_status=batch.processing_status,
        item_count=batch.item_count,
        results=results,
    )


@router.get("/sync/queue")
async def synchronization_queue(
    page: int = Query(1, ge=1), page_size: int = Query(10, ge=1, le=50),
    office_id: UUID | None = None,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await sync_queue.queue(db, ctx, page, page_size, office_id)


@router.post("/sync/queue/{case_id}/manual", status_code=201)
async def submit_late_evidence(
    case_id: UUID, payload: sync_queue.Witness,
    ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db),
):
    return await sync_queue.submit_manual(db, ctx, case_id, payload)
