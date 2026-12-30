from datetime import date
from typing import Literal
from uuid import UUID

from collections import defaultdict

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.dependencies import require_attendance_session
from app.attendance import repositories
from app.attendance.schemas import (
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
from app.attendance.services import approval_service, attendance_engine, break_service, reporting_service, session_service, sync_service
from app.attendance.services.attendance_engine import SubmissionResult
from app.biometrics.services._common import require_self_employee
from app.biometrics.services.pipeline import FaceProcessingPipeline, get_face_pipeline
from app.core.config import get_settings
from app.models.entities import AttendanceApproval, AttendanceEvent, AttendanceException, AttendanceRecord, Office, Shift, User
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.base import pages
from app.schemas.common import PaginatedResponse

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
    codes: dict[UUID, list[str]] = defaultdict(list)
    if record_ids:
        rows = (await db.scalars(
            select(AttendanceException).where(
                AttendanceException.attendance_record_id.in_(record_ids)
            )
        )).all()
        for row in rows:
            if row.attendance_record_id:
                codes[row.attendance_record_id].append(row.code)
    office_ids = {record.office_id for record in records}
    office_names = dict((await db.execute(
        select(Office.id, Office.name).where(Office.id.in_(office_ids))
    )).all()) if office_ids else {}
    location_reviews = {}
    decisions = {}
    if record_ids:
        events = await db.scalars(
            select(AttendanceEvent).where(
                AttendanceEvent.attendance_record_id.in_(record_ids),
                AttendanceEvent.geofence_status.in_(("outside", "poor_accuracy", "manual_review")),
            ).distinct(AttendanceEvent.attendance_record_id).order_by(
                AttendanceEvent.attendance_record_id, AttendanceEvent.event_timestamp.desc(), AttendanceEvent.created_at.desc(),
            )
        )
        for event in events:
            location_reviews[event.attendance_record_id] = _location_review(event)
        approvals = await db.scalars(
            select(AttendanceApproval).where(AttendanceApproval.attendance_record_id.in_(record_ids))
            .distinct(AttendanceApproval.attendance_record_id).order_by(
                AttendanceApproval.attendance_record_id, AttendanceApproval.created_at.desc(), AttendanceApproval.id.desc(),
            )
        )
        decisions = {approval.attendance_record_id: approval for approval in approvals}
    shift_ids = {record.shift_id for record in records if record.shift_id}
    shift_names = dict((await db.execute(
        select(Shift.id, Shift.name).where(Shift.id.in_(shift_ids))
    )).all()) if shift_ids else {}
    return [
        AttendanceRecordResponse.model_validate(record).model_copy(
            update={
                "exception_codes": sorted(set(codes.get(record.id, []))),
                "shift_name": shift_names.get(record.shift_id),
                "office_name": office_names.get(record.office_id),
                "location_review": location_reviews.get(record.id),
                "latest_review_decision": decisions[record.id].decision if record.id in decisions else None,
                "latest_review_comments": decisions[record.id].comments if record.id in decisions else None,
                "latest_review_at": decisions[record.id].created_at if record.id in decisions else None,
            }
        )
        for record in records
    ]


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


@router.get("/records", response_model=PaginatedResponse[AttendanceRecordResponse])
async def list_attendance_records(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    attendance_status: str | None = Query(default=None, max_length=40),
    office_id: UUID | None = Query(default=None),
    organization_id: UUID | None = Query(default=None),
    all_organizations: bool = Query(default=False),
    service_line: str | None = Query(default=None, pattern="^(security|cleaning|manpower)$"),
    date_from: date | None = Query(default=None),
    date_to: date | None = Query(default=None),
    duration_exception: Literal["early_departure", "work_shortfall"] | None = None,
    exception_code: str | None = Query(None, max_length=60),
    primary_only: bool = False,
    search: str | None = Query(default=None, max_length=120),
    shift_search: str | None = Query(default=None, max_length=120),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await repositories.list_records(
        db,
        ctx,
        page=page,
        page_size=page_size,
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
        search=search.strip() if search else None,
        shift_search=shift_search.strip() if shift_search else None,
    )
    return PaginatedResponse(
        items=await _record_responses(db, items),
        total=total,
        page=page,
        page_size=page_size,
        pages=pages(total, page_size),
    )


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
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    date_from: date | None = None,
    date_to: date | None = None,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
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
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    items, total = await approval_service.pending_approvals(db, ctx, page=page, page_size=page_size)
    return PaginatedResponse(
        items=await _record_responses(db, items),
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
    payload: AttendanceSessionCreate,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    await _limit(ctx, "session")
    session, details = await session_service.create_session(db, ctx, payload, pipeline)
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
    result = await attendance_engine.check_in(db, ctx, payload, pipeline)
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
    result = await attendance_engine.check_out(db, ctx, payload, pipeline)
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
    payload: SyncBatchRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
):
    await _limit(ctx, "sync")
    await sync_service.sync_batch(db, ctx, payload, pipeline)
    await db.commit()
    return await _batch_response(db, ctx, payload.batch_id)


@router.get("/sync/batches/{batch_id}", response_model=SyncBatchResponse)
async def get_sync_batch(batch_id: str, ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    return await _batch_response(db, ctx, batch_id)


async def _batch_response(db: AsyncSession, ctx: TenantContext, batch_id: str) -> SyncBatchResponse:
    batch, results = await sync_service.results_for_batch(db, ctx, batch_id)
    return SyncBatchResponse(
        id=batch.id,
        batch_id=batch.batch_id,
        employee_id=batch.employee_id,
        received_at=batch.received_at,
        processing_status=batch.processing_status,
        item_count=batch.item_count,
        results=results,
    )
