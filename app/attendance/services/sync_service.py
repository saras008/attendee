import hashlib
import json
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import add_exception, get_submission_event
from app.attendance.schemas import (
    CheckInRequest,
    EvidenceBase,
    SyncBatchRequest,
    SyncItem,
    SyncItemResult,
)
from app.attendance.services.attendance_engine import _check_in_locked, _check_out_locked
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.offline_grants import authorize
from app.attendance.services.policy import employee_policy
from app.backups.receipts import fingerprint
from app.biometrics.services._common import hash_secret, require_self_employee, utcnow
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError
from app.models.entities import (
    AttendanceEvent,
    AttendanceSession,
    AttendanceSyncBatch,
    BiometricVerificationSession,
    Employee,
    Organization,
)
from app.permissions.context import TenantContext


def _as_evidence(item: SyncItem) -> EvidenceBase:
    model = CheckInRequest if item.event_type == "check_in" else EvidenceBase
    return model(
        session_id=item.session_id,
        session_token=item.session_token,
        latitude=item.latitude,
        longitude=item.longitude,
        gps_accuracy_meters=item.gps_accuracy_meters,
        device_timestamp=item.device_timestamp,
        gps_captured_at=item.gps_captured_at,
        is_mock_location=item.is_mock_location,
        time_exception_reason=item.time_exception_reason,
        selfie_frame=item.selfie_frame,
        idempotency_key=item.idempotency_key,
        biometric_evidence=item.biometric_evidence,
        client_event_id=item.client_event_id,
        outside_geofence_reason=item.outside_geofence_reason,
    )


async def _consume_rejected_session(
    db: AsyncSession, ctx: TenantContext, session_id: UUID, token: str, now: datetime
) -> None:
    await db.execute(
        sql_update(AttendanceSession)
        .where(
            AttendanceSession.id == session_id,
            AttendanceSession.organization_id == ctx.organization_id,
            AttendanceSession.status == "issued",
            AttendanceSession.session_token_hash == hash_secret(token),
        )
        .values(status="consumed", consumed_at=now)
    )
    session = await db.get(AttendanceSession, session_id)
    if session:
        await db.execute(
            sql_update(BiometricVerificationSession)
            .where(
                BiometricVerificationSession.id == session.biometric_verification_session_id,
                BiometricVerificationSession.status == "awaiting_capture",
            )
            .values(status="consumed", consumed_at=now, challenge_consumed_at=now)
        )


def _result_for_event(event: AttendanceEvent | None, client_event_id: str) -> SyncItemResult:
    if event is None:
        return SyncItemResult(client_event_id=client_event_id, status="rejected",
                              rejection_reason="event_not_found")
    status = event.sync_status or "rejected"
    return SyncItemResult(
        client_event_id=client_event_id,
        status=status if status in {"accepted", "pending_review", "rejected", "duplicate"} else "rejected",
        attendance_id=event.attendance_record_id,
        event_id=event.id,
        rejection_reason=event.rejection_reason,
    )


async def _batch_and_first_event(
    db: AsyncSession, organization_id: UUID, employee_id: UUID, payload: SyncBatchRequest
) -> tuple[AttendanceSyncBatch | None, AttendanceEvent | None]:
    """Read both replay keys in one snapshot after locking the employee."""
    first = payload.items[0]
    same_client = AttendanceEvent.client_event_id == first.client_event_id
    same_key = AttendanceEvent.idempotency_key == first.idempotency_key
    row = (
        await db.execute(
            select(AttendanceSyncBatch, AttendanceEvent)
            .select_from(Employee)
            .where(Employee.id == employee_id, Employee.organization_id == organization_id)
            .outerjoin(
                AttendanceSyncBatch,
                and_(
                    AttendanceSyncBatch.organization_id == Employee.organization_id,
                    AttendanceSyncBatch.employee_id == Employee.id,
                    AttendanceSyncBatch.batch_id == payload.batch_id,
                ),
            )
            .outerjoin(
                AttendanceEvent,
                and_(
                    AttendanceSyncBatch.id.is_(None),
                    AttendanceEvent.organization_id == Employee.organization_id,
                    AttendanceEvent.employee_id == Employee.id,
                    same_client | same_key,
                ),
            )
            .order_by(same_client.desc().nulls_last())
            .limit(1)
        )
    ).one_or_none()
    return (row[0], row[1]) if row else (None, None)


async def sync_batch(
    db: AsyncSession,
    ctx: TenantContext,
    payload: SyncBatchRequest,
    pipeline: FaceProcessingPipeline | None,
    *,
    binding_id: UUID | None = None,
    now: datetime | None = None,
) -> AttendanceSyncBatch:
    settings = get_settings()
    employee = await require_self_employee(db, ctx, for_update=True)
    server_now = now or utcnow()
    existing, first_event = await _batch_and_first_event(db, ctx.organization_id, employee.id, payload)
    # The employee lock serializes simultaneous worker and foreground submissions.
    digest = hashlib.sha256(json.dumps(
        [str(binding_id), payload.model_dump(mode="json")],
        sort_keys=True, separators=(",", ":"), allow_nan=False,
    ).encode()).hexdigest()
    if existing is not None:
        if existing.item_results:
            saved = existing.item_results[0].get("_request_digest")
            if saved is not None:
                matches = saved == digest
            else:
                matches = [r.get("client_event_id") for r in existing.item_results] == [
                    item.client_event_id for item in payload.items
                ]
            if not matches:
                raise ConflictError("Sync batch content differs from original")
        return existing
    batch = AttendanceSyncBatch(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        batch_id=payload.batch_id,
        received_at=server_now,
        processing_status="processing",
        item_count=len(payload.items),
    )
    results: list[SyncItemResult] = []
    max_skew = timedelta(seconds=settings.attendance_max_clock_skew_seconds)
    offline_window = timedelta(minutes=min(1440, settings.attendance_offline_window_minutes))

    for index, item in enumerate(payload.items[: settings.attendance_max_sync_items]):
        grant, denial, session = await authorize(db, ctx, employee, binding_id, item, server_now)
        if employee.service_line == "driver" and not grant and not denial:
            denial = "offline_grant_required"
        if denial:
            if denial == "stale_offline_event" and grant is not None:
                from app.attendance.services.sync_queue import register_late
                await register_late(db, ctx, employee, grant, item)
            results.append(SyncItemResult(client_event_id=item.client_event_id, status="rejected",
                                          rejection_reason=denial))
            continue
        # Use the prefetched event only after authorization. Subsequent items
        # must also see events created by earlier savepoints in this batch.
        prior = first_event if index == 0 else await get_submission_event(
            db, ctx.organization_id, employee.id, item.client_event_id, item.idempotency_key,
            client_first=True,
        )
        if prior is not None:
            saved = (prior.metadata_json or {}).get("_submission_digest")
            if (prior.device_timestamp == item.device_timestamp and prior.event_type == item.event_type
                    and (not saved or saved == fingerprint(item.event_type, _as_evidence(item)))):
                results.append(SyncItemResult(
                    client_event_id=item.client_event_id,
                    status="rejected" if (prior.metadata_json or {}).get("attendance_status") == "rejected" else "duplicate",
                    attendance_id=prior.attendance_record_id, event_id=prior.id,
                    rejection_reason=(prior.rejection_reason if (prior.metadata_json or {}).get("attendance_status") == "rejected"
                                      else "duplicate_event"),
                ))
            else:
                results.append(SyncItemResult(
                    client_event_id=item.client_event_id, status="rejected",
                    event_id=prior.id, rejection_reason="altered_event",
                ))
            continue
        if grant and grant.consumed_at:
            results.append(SyncItemResult(client_event_id=item.client_event_id, status="rejected",
                                          rejection_reason="grant_already_used"))
            continue
        if grant:
            grant.consumed_at = server_now
        rejection: str | None = None
        # Signed submissions already loaded the scoped session with their grant.
        # The engine still consumes it via a conditional UPDATE inside the savepoint.
        if grant is None:
            session = await db.get(AttendanceSession, item.session_id)
        if session is None or session.organization_id != ctx.organization_id or session.employee_id != employee.id:
            rejection = "invalid_attendance_session"
        else:
            if grant and session.status != "issued":
                rejection = "inactive_attendance_session"
            elif item.device_timestamp > server_now + max_skew:
                rejection = "device_clock_inconsistency"
            elif server_now - item.device_timestamp > offline_window:
                rejection = "stale_offline_event"
            elif session.created_at and item.device_timestamp < session.created_at - max_skew:
                rejection = "altered_device_timestamp"
            elif session.policy_snapshot:
                rules = session.policy_snapshot
                if not rules.get("allow_offline_submission"):
                    rejection = "offline_submission_disabled"
                elif server_now - item.device_timestamp > timedelta(minutes=rules["offline_window_minutes"]):
                    rejection = "stale_offline_event"
            else:
                organization = await db.get(Organization, ctx.organization_id)
                policy = await employee_policy(
                    db, employee=employee, office_id=session.office_id,
                    on_date=item.device_timestamp.astimezone(ZoneInfo(organization.timezone)).date(),
                    now=server_now,
                )
                if not policy.allow_offline_submission:
                    rejection = "offline_submission_disabled"

        if rejection:
            if (session is not None and session.organization_id == ctx.organization_id
                    and session.employee_id == employee.id and session.status == "issued"):
                async with db.begin_nested():
                    await _consume_rejected_session(db, ctx, item.session_id, item.session_token, server_now)
                    await add_exception(
                        db, organization_id=ctx.organization_id, employee_id=employee.id,
                        code=rejection, severity="warning",
                        details={"client_event_id": item.client_event_id},
                    )
            results.append(SyncItemResult(
                client_event_id=item.client_event_id, status="rejected", rejection_reason=rejection
            ))
            continue

        try:
            async with db.begin_nested():
                # The outer employee lock survives each savepoint. The scoped
                # lookup above already ruled out both client and idempotency keys.
                submit = _check_in_locked if item.event_type == "check_in" else _check_out_locked
                result = await submit(
                    db, ctx, _as_evidence(item), pipeline, employee=employee,
                    server_now=server_now, source="offline", sync_status="pending_review", grant=grant,
                )
                if result.attendance_status == "rejected":
                    status = "rejected"
                    reason = ("outside_geofence_rejected" if "outside_geofence_rejected" in result.exceptions
                              else ", ".join(result.exceptions) or "verification_failed")
                else:
                    # Contract: offline batch items are forced to pending_review so they
                    # require human review before becoming final attendance.
                    status = "pending_review"
                    reason = (
                        ", ".join(result.exceptions)
                        or "offline_submission_requires_review"
                    )
                    if result.record is not None:
                        result.record.attendance_status = "pending_review"
                        result.record.approval_status = "pending"
                        result.record.status = "pending"
                        if result.event and result.event.event_type == "check_in":
                            result.record.check_in_status = "pending_review"
                        if result.event and result.event.event_type == "check_out":
                            result.record.check_out_status = "pending_review"
                if result.event is not None:
                    result.event.sync_status = status
                    result.event.rejection_reason = reason[:100] if reason else None
                    result.event.sync_batch_id = payload.batch_id
                    result.event.metadata_json = {
                        **(result.event.metadata_json or {}),
                        "batch_id": payload.batch_id,
                    }
                results.append(SyncItemResult(
                    client_event_id=item.client_event_id, status=status,
                    attendance_id=result.record.id if result.record else None,
                    event_id=result.event.id if result.event else None,
                    rejection_reason=reason,
                ))
        except AppError as exc:
            if exc.status_code >= 500 or exc.status_code == 429:
                raise
            results.append(SyncItemResult(
                client_event_id=item.client_event_id, status="rejected",
                rejection_reason=str(exc.detail)[:100],
            ))

    batch.item_results = [item.model_dump(mode="json") for item in results]
    if batch.item_results:
        batch.item_results[0]["_request_digest"] = digest
    rejected = sum(1 for item in results if item.status == "rejected")
    batch.processing_status = "completed" if rejected == 0 else (
        "partial" if rejected < len(results) else "failed"
    )
    # The employee lock covers the batch lookup through commit. Persist the
    # final response once, outside the individual item savepoints.
    db.add(batch)
    await log_attendance_audit(
        db, organization_id=ctx.organization_id, action="attendance.sync_completed",
        decision="success" if batch.processing_status == "completed" else "review",
        actor_user_id=ctx.user.id, employee_id=employee.id,
        metadata={
            "batch_id": payload.batch_id,
            "item_count": len(payload.items),
            "accepted": sum(1 for item in results if item.status == "accepted"),
            "pending_review": sum(1 for item in results if item.status == "pending_review"),
            "duplicate": sum(1 for item in results if item.status == "duplicate"),
            "rejected": rejected,
        },
    )
    await db.flush()
    return batch


async def results_for_batch(
    db: AsyncSession, ctx: TenantContext, batch_id: str
) -> tuple[AttendanceSyncBatch, list[SyncItemResult]]:
    employee = await require_self_employee(db, ctx)
    batch = await db.scalar(
        select(AttendanceSyncBatch).where(
            AttendanceSyncBatch.batch_id == batch_id,
            AttendanceSyncBatch.organization_id == ctx.organization_id,
            AttendanceSyncBatch.employee_id == employee.id,
        )
    )
    if batch is None:
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Sync batch not found")
    if batch.item_results is not None:
        return batch, [SyncItemResult.model_validate(item) for item in batch.item_results]
    events = (await db.scalars(
        select(AttendanceEvent).where(
            AttendanceEvent.organization_id == ctx.organization_id,
            AttendanceEvent.employee_id == employee.id,
            AttendanceEvent.source == "offline",
            AttendanceEvent.sync_batch_id == batch_id,
        ).order_by(AttendanceEvent.created_at.asc())
    )).all()
    if not events:
        # Backward-compatible fallback for events created before sync_batch_id column.
        events = (await db.scalars(
            select(AttendanceEvent).where(
                AttendanceEvent.organization_id == ctx.organization_id,
                AttendanceEvent.employee_id == employee.id,
                AttendanceEvent.source == "offline",
                AttendanceEvent.metadata_json["batch_id"].as_string() == batch_id,
            ).order_by(AttendanceEvent.created_at.asc())
        )).all()
    return batch, [_result_for_event(event, event.client_event_id or "") for event in events]
