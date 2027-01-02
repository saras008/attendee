from dataclasses import dataclass
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import TypeAdapter
from sqlalchemy import select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import (
    BiometricEvidenceResult,
    CalculationResult,
    GeofenceResult,
    PolicySnapshot,
    WorkWindow,
)
from app.attendance.repositories import (
    add_exception,
    get_open_record,
    get_record_for_workday,
    get_submission_event,
    require_accessible_office,
    resolve_check_in_assignment,
)
from app.attendance.schemas import BiometricEvidence, EvidenceBase
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.calculator import calculate, work_target_minutes
from app.attendance.services.calendar import non_work_reason
from app.attendance.services.geofence import validate_geofence
from app.attendance.services.policy import decision_policy, policy_references
from app.backups.receipts import fingerprint
from app.biometrics.schemas.verification import VerificationCaptureRequest
from app.biometrics.services import biometric_verification
from app.biometrics.services._common import hash_secret, require_self_employee, utcnow
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, ForbiddenError, ValidationError
from app.driver.policy import entry_service
from app.driver.workday import driver_window, require_closed_break
from app.models.entities import (
    AttendanceEvent,
    AttendanceRecord,
    AttendanceSession,
    Employee,
    Office,
    OfflineGrant,
    Organization,
    RosterAssignment,
    Shift,
)
from app.permissions.context import TenantContext
from app.roster.service import ensure_handover_for_checkout, sync_roster_attendance
from app.schedules.services.schedule_service import resolve_work_window
from app.services.attendance_evidence_service import create_attendance_evidence
from app.services.media_object_keys import site_date
from app.services.sync_media_service import as_base64_jpeg, load_direct_upload


@dataclass
class SubmissionResult:
    record: AttendanceRecord | None
    event: AttendanceEvent | None
    attendance_status: str
    approval_status: str
    geofence: GeofenceResult
    biometric: BiometricEvidenceResult
    calculation: CalculationResult
    exceptions: list[str]
    duplicate: bool = False


async def _submission_site(
    db: AsyncSession, organization_id: UUID, office_id: UUID,
) -> tuple[Organization, Office]:
    """Keep both objects in the identity map for policy and evidence checks."""
    row = (await db.execute(
        select(Organization, Office)
        .join(Office, Office.organization_id == Organization.id)
        .where(Organization.id == organization_id, Office.id == office_id)
    )).one_or_none()
    if row is None:
        raise ConflictError("Attendance site is unavailable")
    return row[0], row[1]


async def _consume_session(
    db: AsyncSession, ctx: TenantContext, session_id: UUID, token: str, event_type: str, now: datetime,
    captured_at: datetime | None = None,
) -> AttendanceSession:
    session = await db.scalar(
        sql_update(AttendanceSession)
        .where(
            AttendanceSession.id == session_id,
            AttendanceSession.organization_id == ctx.organization_id,
            AttendanceSession.status == "issued",
            AttendanceSession.event_type == event_type,
            AttendanceSession.session_token_hash == hash_secret(token),
            AttendanceSession.expires_at > (captured_at or now),
            AttendanceSession.consumed_at.is_(None),
        )
        .values(status="consumed", consumed_at=now)
        .returning(AttendanceSession)
    )
    if session is None:
        raise ValidationError("Attendance session is invalid, expired, or already used")
    employee = await require_self_employee(db, ctx)
    if session.employee_id != employee.id:
        raise ForbiddenError("Attendance session belongs to another employee")
    return session


async def _verify_biometric(
    db: AsyncSession,
    ctx: TenantContext,
    session: AttendanceSession,
    evidence: BiometricEvidence,
    pipeline: FaceProcessingPipeline | None,
    captured_at: datetime | None = None,
) -> BiometricEvidenceResult:
    if pipeline is None:
        return BiometricEvidenceResult(
            status="rejected",
            verification_id=None,
            rejection_reason="biometric_unavailable",
            liveness_status="rejected",
            model_version=None,
        )
    try:
        attempt = await biometric_verification.verify(
            db,
            ctx,
            session.biometric_verification_session_id,
            VerificationCaptureRequest(
                session_token=evidence.session_token,
                nonce=evidence.nonce,
                challenge_response=evidence.challenge_response,
                frames=evidence.frames,
            ),
            pipeline, captured_at=captured_at,
        )
    except AppError as exc:
        if exc.code in {"face_consent_required", "face_cooldown"} or exc.status_code >= 500:
            raise
        return BiometricEvidenceResult(
            status="rejected",
            verification_id=None,
            rejection_reason=str(exc.detail),
            liveness_status="rejected",
            model_version=None,
        )
    return BiometricEvidenceResult(
        status=attempt.verification_status,
        verification_id=attempt.id,
        rejection_reason=attempt.rejection_reason,
        liveness_status=attempt.liveness_status,
        model_version=attempt.model_version,
    )


async def _hydrate_direct_frames(
    db: AsyncSession,
    organization_id: UUID,
    evidence: BiometricEvidence,
    captured_date: date,
    operational_date: date | None = None,
) -> None:
    if not evidence.direct_uploads:
        return
    evidence.frames = [
        as_base64_jpeg(
            await load_direct_upload(
                db,
                organization_id=organization_id,
                category="attendance",
                event_uuid=upload.event_uuid,
                captured_date=captured_date,
                object_key=upload.object_key,
                storage_profile_id=upload.storage_profile_id,
                byte_size=upload.byte_size,
                **({"operational_date": operational_date} if operational_date else {}),
            )
        )
        for upload in evidence.direct_uploads
    ]


def attendance_limits(window, values):
    """Inclusive check-in bounds and latest checkout, shared with the session card."""
    if window.kind == "flexible":
        return window.window_start, window.window_end, window.window_end
    start, end = window.scheduled_start, window.scheduled_end
    extra = values.get("emergency_window", {}).get("extra_minutes", 0)
    return (
        start - timedelta(minutes=values["allowed_early_checkin_minutes"]) if start else None,
        start + timedelta(minutes=min(1440, values["allowed_late_checkin_minutes"] + extra)) if start else None,
        end + timedelta(minutes=min(1440, values["allowed_late_checkout_minutes"] + extra)) if end else None,
    )


def time_exception(window, event_type, attempted_at, values):
    if values.get("driver_holiday") and event_type == "check_in":
        return "driver_holiday"
    if not values.get("policy_versions"):
        return None
    if window.non_work_reason == "no_schedule_assignment" and event_type == "check_in":
        return "no_schedule_assignment"
    first, last, closing = attendance_limits(window, values)
    if event_type == "check_in":
        outside = (first and attempted_at < first) or (last and attempted_at > last)
    else:
        outside = closing and attempted_at > closing
    return "outside_attendance_window" if outside else None


def require_unscheduled_policy(values):
    if not all(values.get(key) for key in ("allow_unscheduled_attendance", "biometric_required", "geofence_required")):
        raise ConflictError("Kehadiran tanpa jadwal tidak tersedia. Hubungi supervisor.",
                            code="attendance_unscheduled_disabled")


def _time_gate(window, event_type, attempted_at, values, reason):
    code = time_exception(window, event_type, attempted_at, values)
    if not code:
        return []
    if code == "no_schedule_assignment":
        require_unscheduled_policy(values)
    if not reason or not reason.strip():
        message = ("Tambahkan alasan kehadiran tanpa jadwal." if code == "no_schedule_assignment"
                   else "Tambahkan alasan absensi di luar waktu normal.")
        raise ValidationError(message, code="attendance_time_reason_required")
    return [code]


def _check_location_evidence(payload, values, attempted_at):
    captured = payload.gps_captured_at
    if (not captured or attempted_at.tzinfo is None or
            not 0 <= (attempted_at - captured).total_seconds() <= values["max_gps_age_seconds"]):
        raise ValidationError("Ambil ulang lokasi terkini.", code="attendance_location_retry")
    if values["detect_mock_location"] and payload.is_mock_location is not False:
        raise ValidationError("Lokasi tidak dapat diverifikasi.", code="attendance_location_retry")


async def _gates(
    db: AsyncSession,
    ctx: TenantContext,
    session: AttendanceSession,
    payload: EvidenceBase,
    policy_snapshot: PolicySnapshot,
    pipeline: FaceProcessingPipeline | None,
    now: datetime,
    source: str = "online",
    grant: OfflineGrant | None = None,
    non_work_reason: str | None = None,
    unscheduled: bool = False,
) -> tuple[GeofenceResult, BiometricEvidenceResult, list[str], str | None]:
    values = policy_snapshot.values
    exceptions: list[str] = []
    if values.get("driver_location"):
        _check_location_evidence(payload, values, payload.device_timestamp if source == "offline" else now)
        if payload.gps_accuracy_meters > values["max_gps_accuracy_meters"]:
            raise ValidationError("Akurasi GPS rendah", code="attendance_location_retry")
    if values.get("policy_versions"):
        if values["geofence_required"] and not values.get("driver_location"):
            _check_location_evidence(payload, values, payload.device_timestamp if source == "offline" else now)
        if not values["biometric_required"]:
            if not get_settings().attendance_evidence_enabled or not payload.selfie_frame:
                raise ValidationError("Bukti swafoto wajib tersedia.", code="attendance_selfie_required")
            if payload.biometric_evidence:
                raise ValidationError("Kirim satu swafoto untuk verifikasi dasar.")
    if values.get("geofence_required"):
        try:
            geo = await validate_geofence(
                db,
                organization_id=ctx.organization_id,
                office_id=session.office_id,
                latitude=payload.latitude,
                longitude=payload.longitude,
                gps_accuracy_meters=payload.gps_accuracy_meters,
                policy=values,
                device_timestamp=payload.device_timestamp,
                server_timestamp=now,
                allow_device_time_skew=(source == "offline"),
            )
        except ValidationError:
            geo = GeofenceResult("manual_review", None, int(values.get("geofence_radius_meters", 100)),
                                 payload.gps_accuracy_meters, session.office_id, "invalid_gps_evidence")
    else:
        geo = GeofenceResult("unavailable", None, int(values.get("geofence_radius_meters", 100)),
                             payload.gps_accuracy_meters, session.office_id, "geofence_not_required")
    if unscheduled and geo.status != "inside":
        raise ValidationError("Kehadiran tanpa jadwal harus di lokasi tugas. Perbarui GPS atau hubungi supervisor.",
                              code="attendance_location_retry")
    if values.get("driver_location") and values["geofence_required"] and geo.status != "inside":
        raise ValidationError("Lokasi di luar radius atau tidak dapat diverifikasi")
    if geo.status == "outside":
        exceptions.append("outside_geofence")
    elif geo.status == "poor_accuracy":
        exceptions.append("poor_gps_accuracy")
    elif geo.status == "manual_review":
        exceptions.append(geo.reason or "manual_review")

    if (non_work_reason not in {"approved_leave", "rest_day", "unassigned_shift"}):
        if geo.status == "poor_accuracy":
            raise ValidationError("Akurasi GPS rendah. Ambil lokasi ulang di area terbuka.", code="attendance_location_retry")
        if (geo.status == "outside" and values.get("outside_geofence_action", "review") == "review"
                and not payload.outside_geofence_reason):
            raise ValidationError("Tambahkan alasan untuk mengajukan absensi di luar radius.",
                                  code="attendance_outside_reason_required")
    if payload.biometric_evidence is not None and payload.biometric_evidence.direct_uploads:
        office = await db.get(Office, session.office_id)
        await _hydrate_direct_frames(
            db,
            ctx.organization_id,
            payload.biometric_evidence,
            payload.device_timestamp.date(),
            site_date(payload.device_timestamp, office.timezone if office else None),
        )

    if values.get("biometric_required"):
        if payload.biometric_evidence is None:
            raise ValidationError("Biometric evidence is required")
        bio = await _verify_biometric(db, ctx, session, payload.biometric_evidence, pipeline,
                                      payload.device_timestamp if grant else None)
        if bio.status == "rejected":
            exceptions.append("failed_face_verification")
        elif bio.status == "review_required":
            exceptions.append("uncalibrated_biometric_threshold")
        if values.get("liveness_required") and (
            bio.liveness_status == "rejected" or
            (values.get("policy_versions") and bio.liveness_status != "accepted")
        ):
            exceptions.append("failed_liveness")
    else:
        bio = BiometricEvidenceResult("not_required", None, None, "not_required", None)
    return geo, bio, exceptions, None


def _decide(
    calculation: CalculationResult,
    *,
    non_work_reason: str | None,
    geo: GeofenceResult,
    bio: BiometricEvidenceResult,
    values: dict,
    gate_codes: tuple[str, ...] = (),
    enforce_outside_policy: bool = False,
) -> tuple[str, str, list[str]]:
    # Missing checkout depends on the deadline, not the initial check-in event.
    codes = [code for code in calculation.exception_codes if code != "missing_check_out"]
    codes.extend(gate_codes)
    if non_work_reason:
        codes.append(non_work_reason)
    if geo.status == "outside":
        codes.append("outside_geofence")
        if enforce_outside_policy and values.get("outside_geofence_action") == "reject":
            codes.append("outside_geofence_rejected")
    if bio.status == "rejected" or ("no_schedule_assignment" in gate_codes and bio.status != "verified"):
        codes.append("failed_face_verification")
    if any(code in codes for code in (
        "failed_face_verification", "failed_liveness", "invalid_gps_evidence",
        "approved_leave", "rest_day", "unassigned_shift", "outside_geofence_rejected",
    )):
        return "rejected", "not_applicable", sorted(set(codes))
    needs_review = (
        bio.status == "review_required"
        or geo.status in {"outside", "poor_accuracy", "manual_review"}
        or bool({"no_schedule_assignment", "schedule_mismatch", "outside_attendance_window"} & set(codes))
        or (values.get("policy_versions") and (
            values.get("require_hr_approval") or values.get("require_supervisor_approval")
            or (values.get("geofence_required") and geo.status == "unavailable")
        ))
    )
    if needs_review:
        # Location and schedule violations always go to a human, even when the
        # policy does not require approval for ordinary shifts.
        return "pending_review", "pending", sorted(set(codes))
    status = calculation.attendance_status
    # A check-in has no check-out yet; the pure calculator flags that as
    # pending_review. Once gates pass, the open record is operational, not a review item.
    if (
        status == "pending_review"
        and calculation.actual_check_out is None
        and non_work_reason is None
        and (geo.status == "inside" or geo.reason == "geofence_not_required")
        and bio.status in {"verified", "not_required"}
    ):
        status = "late" if calculation.late_minutes > 0 else "present"
    return status, "not_required", sorted(set(codes))


async def _build_event(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    session: AttendanceSession,
    employee: Employee,
    event_type: str,
    payload: EvidenceBase,
    now: datetime,
    geo: GeofenceResult,
    bio: BiometricEvidenceResult,
    status: str,
    reason: str | None,
    source: str,
    sync_status: str | None,
    record_id: UUID | None,
    policy_snapshot: dict | None = None,
) -> AttendanceEvent:
    event = AttendanceEvent(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        attendance_record_id=record_id,
        event_type=event_type,
        event_timestamp=payload.device_timestamp if source == "offline" else now,
        server_received_at=now,
        device_timestamp=payload.device_timestamp,
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        geofence_status=geo.status,
        geofence_result=geo.as_dict(),
        biometric_verification_id=bio.verification_id,
        biometric_status=bio.status,
        idempotency_key=payload.idempotency_key,
        client_event_id=payload.client_event_id,
        source=source,
        sync_status=sync_status,
        rejection_reason=reason,
        metadata_json={
            "_submission_digest": fingerprint(event_type, payload),
            "policy_id": (policy_snapshot or {}).get("policy_id", str(session.policy_id)),
            "outside_geofence_action": (policy_snapshot or {}).get("outside_geofence_action", "review"),
            "policy_snapshot": policy_snapshot or {},
            "attendance_status": status,
            **({"time_exception_reason": payload.time_exception_reason} if payload.time_exception_reason else {}),
            **({"outside_geofence_reason": payload.outside_geofence_reason}
               if geo.status == "outside" and payload.outside_geofence_reason else {}),
        },
    )
    db.add(event)
    await db.flush()
    return event


_WINDOW = TypeAdapter(WorkWindow)


async def policy_window(db, employee, office, workday, now, duty, record, rules):
    if record and rules.get("work_window"):
        return _WINDOW.validate_python(rules["work_window"])
    if duty is None:
        window = await resolve_work_window(
            db, employee, workday, now, site_timezone=office.timezone if rules.get("policy_versions") else None
        )
    else:
        from app.schedules.services.schedule_service import _window
        shift = await db.get(Shift, duty.shift_id) if duty.shift_id else None
        window = _window(
            employee=employee, workday=workday, schedule=None, tz_name=office.timezone,
            kind="fixed", is_working_day=True, non_work_reason=None, shift_id=duty.shift_id,
            scheduled_start=duty.planned_start, scheduled_end=duty.planned_end,
            grace_minutes=shift.grace_period_minutes if shift else rules.get("grace_period_minutes", 0),
            break_minutes=getattr(shift, "break_duration_minutes", 0) or 0,
        )
    window = await driver_window(db, employee, office, window, rules, duty)
    assigned_shift = await db.get(Shift, window.shift_id) if window.shift_id else None
    if window.shift_id and (not assigned_shift or assigned_shift.organization_id != employee.organization_id
                            or assigned_shift.office_id != office.id):
        raise ConflictError("Shift tidak sesuai dengan lokasi operasional.")
    if rules.get("policy_versions"):
        if assigned_shift:
            if not assigned_shift.inherit_grace:
                rules["shift_grace_minutes"] = assigned_shift.grace_period_minutes
        elif not duty and window.grace_minutes > 0:
            rules["shift_grace_minutes"] = window.grace_minutes
    return window


def checkout_deadline(record: AttendanceRecord) -> datetime:
    rules = record.policy_snapshot or {}
    window = rules.get("work_window") or {}
    if window.get("kind") == "flexible" and window.get("window_end"):
        return datetime.fromisoformat(window["window_end"])
    end = record.scheduled_check_out
    if not end and window.get("scheduled_end"):
        end = datetime.fromisoformat(window["scheduled_end"])
    # Legacy unscheduled records can span midnight or a full 24-hour shift.
    if not end:
        end = record.actual_check_in + timedelta(hours=24)
    return end + timedelta(minutes=rules.get("allowed_late_checkout_minutes", 120))


async def require_available_shift(db: AsyncSession, ctx: TenantContext, employee_id: UUID,
                                  workday: date, duty, attempted_at: datetime):
    active = await get_open_record(db, ctx.organization_id, employee_id, on_date=workday)
    if not active:
        return
    same_shift = (
        active.attendance_date == workday
        and (not duty or not active.roster_assignment_id or active.roster_assignment_id == duty.id)
    )
    if same_shift or attempted_at <= checkout_deadline(active):
        raise ConflictError(
            f"Absen masuk tanggal {active.attendance_date:%d-%m-%Y} belum memiliki absen pulang. "
            "Jika lupa absen pulang, ajukan koreksi kepada supervisor atau HR.",
            code="attendance_open_shift",
        )


async def _prepare_context(
    db: AsyncSession, ctx: TenantContext, session: AttendanceSession, workday: date, now: datetime, duty=None, record=None, grant=None
):
    employee = await require_self_employee(db, ctx)
    office = await db.get(Office, session.office_id)
    await require_accessible_office(db, ctx, employee.id, session.office_id, duty_id=duty.id if duty else None)
    snapshot = await decision_policy(db, employee, office, workday, now, record=record, duty=duty)
    if grant and (grant.assignment_id != (duty.id if duty else None)
                  or grant.workday != workday or grant.policy != snapshot.as_dict()):
        raise ConflictError("Offline assignment or policy changed")
    rules = snapshot.values
    if (
        session.policy_snapshot or rules.get("policy_versions") or rules.get("driver_location")
    ) and session.policy_snapshot != snapshot.as_dict():
        raise ConflictError("Kebijakan atau penugasan berubah. Buat sesi baru.")
    if duty and (duty.organization_id, duty.office_id, duty.employee_id) != (
        ctx.organization_id, office.id, employee.id
    ):
        raise ConflictError("Penugasan tidak sesuai dengan sesi.")
    if record and rules.get("work_window"):
        return employee, _WINDOW.validate_python(rules["work_window"]), snapshot, rules.get("non_work_reason")
    window = await policy_window(db, employee, office, workday, now, duty, record, rules)
    calendar_reason = await non_work_reason(
        db, organization_id=ctx.organization_id, employee_id=employee.id, workday=workday
    )
    if calendar_reason == "holiday" and rules.get("driver_holiday"):
        calendar_reason = None
    reason = calendar_reason or (window.non_work_reason if not window.is_working_day else None)
    if rules.get("policy_versions") or rules.get("driver_location"):
        rules["work_window"] = _WINDOW.dump_python(window, mode="json")
        rules["non_work_reason"] = reason
    return employee, window, snapshot, reason


async def check_in(
    db: AsyncSession,
    ctx: TenantContext,
    payload: EvidenceBase,
    pipeline: FaceProcessingPipeline | None,
    *,
    now: datetime | None = None,
    source: str = "online",
    grant: OfflineGrant | None = None,
    sync_status: str | None = None,
) -> SubmissionResult:
    server_now = now or utcnow()
    employee = await require_self_employee(db, ctx, for_update=True)
    duplicate = await get_submission_event(
        db, ctx.organization_id, employee.id, payload.client_event_id, payload.idempotency_key,
        client_first=False,
    )
    if duplicate is not None:
        saved = (duplicate.metadata_json or {}).get("_submission_digest")
        if duplicate.event_type != "check_in" or (saved and saved != fingerprint("check_in", payload)):
            raise ConflictError("Attendance transaction content differs from original")
        record = await db.get(AttendanceRecord, duplicate.attendance_record_id) if duplicate.attendance_record_id else None
        return SubmissionResult(
            record=record,
            event=duplicate,
            attendance_status=record.attendance_status if record else "rejected",
            approval_status=record.approval_status if record else "not_applicable",
            geofence=GeofenceResult("unavailable", None, 0, payload.gps_accuracy_meters,
                                    duplicate.organization_id, "duplicate_event"),
            biometric=BiometricEvidenceResult(duplicate.biometric_status, None,
                                              duplicate.rejection_reason, "not_evaluated", None),
            calculation=CalculationResult(None, None, None, None, 0, 0, 0, 0, 0, "pending_review", ()),
            exceptions=[],
            duplicate=True,
        )

    return await _check_in_locked(
        db, ctx, payload, pipeline, employee=employee, server_now=server_now,
        source=source, grant=grant, sync_status=sync_status,
    )


async def _check_in_locked(
    db: AsyncSession,
    ctx: TenantContext,
    payload: EvidenceBase,
    pipeline: FaceProcessingPipeline | None,
    *,
    employee: Employee,
    server_now: datetime,
    source: str,
    grant: OfflineGrant | None,
    sync_status: str | None,
) -> SubmissionResult:
    """Caller locked the employee and ruled out both event keys in this transaction."""
    attempted_at = payload.device_timestamp if source == "offline" else server_now
    session = await _consume_session(db, ctx, payload.session_id, payload.session_token, "check_in", server_now,
                                     attempted_at if grant else None)
    _organization, office = await _submission_site(db, ctx.organization_id, session.office_id)
    workday = attempted_at.astimezone(ZoneInfo(office.timezone)).date()
    _, duty = await resolve_check_in_assignment(
        db, ctx, employee.id, workday, attempted_at, session.office_id, for_update=True
    )
    if duty:
        workday = duty.duty_date
        if duty.attendance_record_id:
            raise ConflictError("Penugasan ini sudah memiliki catatan absensi.")
    await require_available_shift(db, ctx, employee.id, workday, duty, attempted_at)
    employee, window, snapshot, reason = await _prepare_context(db, ctx, session, workday, attempted_at, duty, grant=grant)
    time_codes = _time_gate(window, session.event_type, attempted_at, snapshot.values, payload.time_exception_reason)
    geo, bio, gate_codes, _ = await _gates(
        db, ctx, session, payload, snapshot, pipeline, server_now, source=source, grant=grant, non_work_reason=reason,
        unscheduled="no_schedule_assignment" in time_codes,
    )
    calculation = calculate(
        window,
        roster_assigned=duty is not None,
        check_in=attempted_at,
        check_out=None,
        policy=snapshot.values,
        non_work_reason=reason,
    )
    status, approval, codes = _decide(
        calculation, non_work_reason=reason, geo=geo, bio=bio, values=snapshot.values,
        gate_codes=tuple(gate_codes + time_codes), enforce_outside_policy=True,
    )
    existing = await get_record_for_workday(db, ctx.organization_id, employee.id, workday, duty.id if duty else None)
    if existing is not None and existing.actual_check_in is not None:
        if existing.actual_check_out is not None:
            raise ConflictError("Check-out has already been recorded")
        raise ConflictError("An active check-in already exists for this workday")
    if existing is None or status == "rejected":
        record = AttendanceRecord(
            service_line_at_entry=entry_service(employee, duty),
            organization_id=ctx.organization_id,
            employee_id=employee.id,
            office_id=session.office_id,
            attendance_type="check_in",
            roster_assignment_id=duty.id if duty else None,
            status={"pending_review": "pending", "rejected": "rejected"}.get(status, "active"),
            occurred_at=attempted_at,
            received_at=server_now,
            idempotency_key=payload.idempotency_key,
            latitude=payload.latitude,
            longitude=payload.longitude,
            gps_accuracy=payload.gps_accuracy_meters,
            source=source,
            verification_metadata={
                "biometric_status": bio.status,
                "liveness_status": bio.liveness_status,
                "geofence_status": geo.status,
                "model_version": bio.model_version,
            },
            schedule_id=window.schedule_id,
            shift_id=window.shift_id,
            attendance_date=workday,
            scheduled_check_in=window.scheduled_start,
            scheduled_check_out=window.scheduled_end,
            actual_check_in=attempted_at,
            check_in_status="pending_review" if status == "pending_review" else (
                "rejected" if status == "rejected" else "accepted"
            ),
            attendance_status=status,
            late_minutes=calculation.late_minutes,
            early_departure_minutes=calculation.early_departure_minutes,
            actual_work_minutes=calculation.actual_work_minutes,
            target_work_minutes=work_target_minutes(window, reason),
            overtime_minutes=calculation.overtime_minutes,
            policy_snapshot=snapshot.as_dict(),
            approval_status=approval,
        )
        db.add(record)
    else:
        record = existing
        record.service_line_at_entry = entry_service(employee, duty)
        record.roster_assignment_id = duty.id if duty else None
        record.status = "pending" if status == "pending_review" else "active"
        record.actual_check_in = attempted_at
        record.occurred_at = attempted_at
        record.check_in_status = "pending_review" if status == "pending_review" else (
            "rejected" if status == "rejected" else "accepted"
        )
        record.attendance_status = status
        record.policy_snapshot = snapshot.as_dict()
        record.target_work_minutes = work_target_minutes(window, reason)
        record.verification_metadata = {
            "biometric_status": bio.status,
            "liveness_status": bio.liveness_status,
            "geofence_status": geo.status,
            "model_version": bio.model_version,
        }
    await db.flush()
    if snapshot.values.get("driver_holiday") and status != "rejected":
        from app.driver.scope import reviewers
        from app.models.entities import PolicyNotice
        scope = await reviewers(db, ctx)
        for recipient in scope.recipients(record.office_id, employee.id)[0]:
            db.add(PolicyNotice(organization_id=employee.organization_id, user_id=recipient,
                event=f"driver-holiday:{record.id}", message="Driver melaporkan kerja hari libur. Periksa kehadiran.",
                push_pending=True, email_pending=False))
    if snapshot.values.get("driver_auto_assignment") and status != "rejected":
        from app.models.entities import DriverDuty
        db.add(DriverDuty(attendance_id=record.id, organization_id=employee.organization_id,
                          employee_id=employee.id, office_id=office.id, workday=workday,
                          work_mode=snapshot.values["driver_work_mode"], started_at=attempted_at))
    if record.check_in_status == "accepted" and source != "offline":
        await sync_roster_attendance(db, record)
    event = await _build_event(
        db, ctx, session=session, employee=employee, event_type="check_in", payload=payload,
        now=server_now, geo=geo, bio=bio, status=status,
        reason=("outside_geofence_rejected" if "outside_geofence_rejected" in codes
                else ", ".join(sorted(set(codes)))[:100] or None), source=source, sync_status=sync_status,
        record_id=record.id, policy_snapshot=snapshot.values,
    )
    for code in sorted(set(codes)):
        await add_exception(
            db,
            organization_id=ctx.organization_id,
            employee_id=employee.id,
            code=code,
            severity="critical" if code in {"failed_face_verification", "failed_liveness"} else "warning",
            record_id=record.id,
            event_id=event.id,
            details={
                "workday": workday.isoformat(),
                **({"employee_reason": payload.time_exception_reason} if code in time_codes else {}),
                **({"employee_reason": payload.outside_geofence_reason}
                   if code == "outside_geofence" and payload.outside_geofence_reason
                   and status == "pending_review" else {}),
            },
        )
    await create_attendance_evidence(
        db,
        organization_id=ctx.organization_id,
        employee=employee,
        office=office,
        attendance_record_id=record.id,
        attendance_event_id=event.id,
        event_type="check_in",
        frame_b64=(
            payload.biometric_evidence.frames[0]
            if payload.biometric_evidence and payload.biometric_evidence.frames
            else payload.selfie_frame if snapshot.values.get("policy_versions") else None
        ),
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        captured_at=payload.device_timestamp or attempted_at,
        proof_id=payload.idempotency_key,
        server_received_at=server_now,
    )
    await log_attendance_audit(
        db,
        organization_id=ctx.organization_id,
        action="attendance.check_in",
        decision="success" if status in {"present", "late"} else (
            "review" if status == "pending_review" else "failure"
        ),
        actor_user_id=ctx.user.id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        after={"attendance_status": status, "event_type": "check_in"},
        metadata=policy_references(snapshot.values),
    )
    await db.flush()
    return SubmissionResult(record, event, status, approval, geo, bio, calculation, sorted(set(codes)))


async def checkout_calculation(db, record, window, attempted_at, rules, reason):
    from app.models.entities import AttendanceBreak

    breaks = [
        (item.started_at, item.ended_at)
        for item in (await db.scalars(
            select(AttendanceBreak).where(
                AttendanceBreak.attendance_record_id == record.id,
                AttendanceBreak.status == "closed",
                AttendanceBreak.ended_at.is_not(None),
            )
        )).all()
    ]
    prior_work_minutes = 0
    completed = await db.scalars(select(AttendanceRecord).where(
        AttendanceRecord.organization_id == record.organization_id,
        AttendanceRecord.employee_id == record.employee_id,
        AttendanceRecord.id != record.id,
        AttendanceRecord.attendance_status.notin_(("rejected", "cancelled")),
        AttendanceRecord.actual_check_out.is_not(None),
        AttendanceRecord.actual_check_in < attempted_at,
        (AttendanceRecord.attendance_date == record.attendance_date)
        | (AttendanceRecord.actual_check_out > record.actual_check_in),
    ))
    for previous in completed:
        if previous.actual_check_out > record.actual_check_in:
            raise ConflictError("Waktu kehadiran bertumpang tindih dengan penugasan lain.")
        prior_work_minutes += previous.actual_work_minutes or 0
    return calculate(
        window,
        roster_assigned=record.roster_assignment_id is not None,
        check_in=record.actual_check_in,
        check_out=attempted_at,
        breaks=breaks,
        policy=record.policy_snapshot or rules,
        prior_work_minutes=prior_work_minutes,
        non_work_reason=reason,
    )


async def check_out(
    db: AsyncSession,
    ctx: TenantContext,
    payload: EvidenceBase,
    pipeline: FaceProcessingPipeline | None,
    *,
    now: datetime | None = None,
    source: str = "online",
    grant: OfflineGrant | None = None,
    sync_status: str | None = None,
) -> SubmissionResult:
    server_now = now or utcnow()
    employee = await require_self_employee(db, ctx, for_update=True)
    duplicate = await get_submission_event(
        db, ctx.organization_id, employee.id, payload.client_event_id, payload.idempotency_key,
        client_first=False,
    )
    if duplicate is not None:
        saved = (duplicate.metadata_json or {}).get("_submission_digest")
        if duplicate.event_type != "check_out" or (saved and saved != fingerprint("check_out", payload)):
            raise ConflictError("Attendance transaction content differs from original")
        record = await db.get(AttendanceRecord, duplicate.attendance_record_id) if duplicate.attendance_record_id else None
        rejected = (duplicate.metadata_json or {}).get("attendance_status") == "rejected"
        return SubmissionResult(
            record=record, event=duplicate,
            attendance_status=(duplicate.metadata_json or {}).get("attendance_status", record.attendance_status if record else "rejected"),
            approval_status=record.approval_status if record and not rejected else "not_applicable",
            geofence=GeofenceResult("unavailable", None, 0, payload.gps_accuracy_meters,
                                    duplicate.organization_id, "duplicate_event"),
            biometric=BiometricEvidenceResult(duplicate.biometric_status, None,
                                              duplicate.rejection_reason, "not_evaluated", None),
            calculation=CalculationResult(None, None, None, None, 0, 0, 0, 0, 0, "pending_review", ()),
            exceptions=[duplicate.rejection_reason] if duplicate.rejection_reason else [], duplicate=True,
        )

    return await _check_out_locked(
        db, ctx, payload, pipeline, employee=employee, server_now=server_now,
        source=source, grant=grant, sync_status=sync_status,
    )


async def _check_out_locked(
    db: AsyncSession,
    ctx: TenantContext,
    payload: EvidenceBase,
    pipeline: FaceProcessingPipeline | None,
    *,
    employee: Employee,
    server_now: datetime,
    source: str,
    grant: OfflineGrant | None,
    sync_status: str | None,
) -> SubmissionResult:
    """Caller locked the employee and ruled out both event keys in this transaction."""
    attempted_at = payload.device_timestamp if source == "offline" else server_now
    session = await _consume_session(db, ctx, payload.session_id, payload.session_token, "check_out", server_now,
                                     attempted_at if grant else None)
    organization, office = await _submission_site(db, ctx.organization_id, session.office_id)
    local_today = attempted_at.astimezone(ZoneInfo(organization.timezone)).date()
    record = await get_open_record(db, ctx.organization_id, employee.id, on_date=local_today, for_update=True)
    if record is None:
        today_record = await get_record_for_workday(db, ctx.organization_id, employee.id, local_today)
        if today_record is not None and today_record.actual_check_out is not None:
            raise ConflictError("Check-out has already been recorded")
        raise ConflictError("No active check-in is available for check-out")
    if record.actual_check_out is not None:
        raise ConflictError("Check-out has already been recorded")
    if record.actual_check_in and attempted_at < record.actual_check_in:
        raise ValidationError("Waktu absen pulang mendahului absen masuk.")
    if record.check_out_status == "pending_review":
        raise ConflictError("Absen pulang sedang menunggu review.")
    await require_closed_break(db, record)
    if record.check_in_status == "pending_review":
        raise ConflictError("Absen masuk harus ditinjau sebelum absen pulang.")
    if session.office_id != record.office_id:
        raise ConflictError("Gunakan lokasi absen masuk untuk absen pulang.")
    workday = record.attendance_date or local_today
    duty = await db.get(RosterAssignment, record.roster_assignment_id) if record.roster_assignment_id else None
    employee, window, snapshot, reason = await _prepare_context(
        db, ctx, session, workday, attempted_at, duty, record=record, grant=grant
    )
    override_reason = getattr(payload, "handover_override_reason", None)
    time_codes = _time_gate(window, session.event_type, attempted_at, snapshot.values, payload.time_exception_reason)
    geo, bio, gate_codes, _ = await _gates(
        db, ctx, session, payload, snapshot, pipeline, server_now, source=source, grant=grant, non_work_reason=reason
    )
    calculation = await checkout_calculation(db, record, window, attempted_at, snapshot.values, reason)
    status, approval, codes = _decide(
        calculation, non_work_reason=reason, geo=geo, bio=bio,
        values=snapshot.values, gate_codes=tuple(gate_codes + time_codes), enforce_outside_policy=True,
    )
    if status != "rejected":
        await ensure_handover_for_checkout(
            db, ctx, attendance_record=record, office=office,
            override_reason=override_reason, request=None,
        )
        changes = {
            "actual_check_out": attempted_at.isoformat(),
            "early_departure_minutes": calculation.early_departure_minutes,
            "actual_work_minutes": calculation.actual_work_minutes,
            "applied_break_minutes": calculation.break_minutes,
            "applied_grace_minutes": calculation.applied_grace_minutes,
            "overtime_minutes": calculation.overtime_minutes,
            "target_work_minutes": work_target_minutes(window, reason),
        }
        record.verification_metadata = {
            **record.verification_metadata,
            "check_out_biometric_status": bio.status,
            "check_out_liveness_status": bio.liveness_status,
            "check_out_geofence_status": geo.status,
        }
        if status == "pending_review" or source == "offline":
            status, approval = "pending_review", "pending"
            record.verification_metadata = {
                **record.verification_metadata,
                "checkout_review": {
                    "changes": changes,
                    "before": {"status": record.status, "attendance_status": record.attendance_status,
                               "approval_status": record.approval_status},
                },
            }
            record.check_out_status = "pending_review"
            record.status = "pending"
        else:
            record.actual_check_out = attempted_at
            for field, value in changes.items():
                if field != "actual_check_out":
                    setattr(record, field, value)
            record.check_out_status = "accepted"
            record.status = "completed"
            await sync_roster_attendance(db, record, checked_out=True)
        record.attendance_status = status
        record.approval_status = approval
    else:
        record.check_out_status = "rejected"
    await db.flush()
    event = await _build_event(
        db, ctx, session=session, employee=employee, event_type="check_out", payload=payload,
        now=server_now, geo=geo, bio=bio, status=status,
        reason=("outside_geofence_rejected" if "outside_geofence_rejected" in codes
                else ", ".join(sorted(set(codes)))[:100] or None), source=source, sync_status=sync_status,
        record_id=record.id, policy_snapshot=snapshot.values,
    )
    for code in sorted(set(codes)):
        await add_exception(
            db, organization_id=ctx.organization_id, employee_id=employee.id, code=code,
            severity="critical" if code in {"failed_face_verification", "failed_liveness"} else "warning",
            record_id=record.id, event_id=event.id, details={
                "workday": workday.isoformat(),
                **({"employee_reason": payload.time_exception_reason} if code in time_codes else {}),
                **({"employee_reason": payload.outside_geofence_reason}
                   if code == "outside_geofence" and payload.outside_geofence_reason else {}),
            },
        )
    await create_attendance_evidence(
        db,
        organization_id=ctx.organization_id,
        employee=employee,
        office=office,
        attendance_record_id=record.id,
        attendance_event_id=event.id,
        event_type="check_out",
        frame_b64=(
            payload.biometric_evidence.frames[0]
            if payload.biometric_evidence and payload.biometric_evidence.frames
            else payload.selfie_frame if snapshot.values.get("policy_versions") else None
        ),
        latitude=payload.latitude,
        longitude=payload.longitude,
        gps_accuracy_meters=payload.gps_accuracy_meters,
        captured_at=payload.device_timestamp or attempted_at,
        proof_id=payload.idempotency_key,
        server_received_at=server_now,
    )
    await log_attendance_audit(
        db,
        organization_id=ctx.organization_id,
        action="attendance.check_out",
        decision="success" if status in {"present", "late"} else (
            "review" if status == "pending_review" else "failure"
        ),
        actor_user_id=ctx.user.id,
        employee_id=employee.id,
        attendance_record_id=record.id,
        after={"attendance_status": status, "actual_work_minutes": calculation.actual_work_minutes,
               "overtime_minutes": calculation.overtime_minutes},
        metadata=policy_references(snapshot.values),
    )
    await db.flush()
    return SubmissionResult(record, event, status, approval, geo, bio, calculation, sorted(set(codes)))
