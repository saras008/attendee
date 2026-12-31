import secrets
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from zoneinfo import ZoneInfo

from app.attendance.repositories import (
    get_attendance_session, get_open_record, require_accessible_office, resolve_check_in_assignment,
)
from app.attendance.schemas import AttendanceSessionCreate, SessionPolicy
from app.attendance.services.attendance_engine import attendance_limits, policy_window, require_available_shift, require_unscheduled_policy, time_exception
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.policy import decision_policy
from app.biometrics.services import biometric_verification
from app.biometrics.services._common import hash_secret, utcnow
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.driver.workday import require_closed_break
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.models.entities import OfflineGrant, AttendanceSession, Office, Organization
from app.permissions.context import TenantContext
from app.biometrics.services._common import require_self_employee
from app.biometrics.services.face_liveness import CHALLENGES


async def create_session(
    db: AsyncSession,
    ctx: TenantContext,
    payload: AttendanceSessionCreate,
    pipeline: FaceProcessingPipeline | None,
    *,
    binding_id: UUID | None = None,
    now: datetime | None = None,
) -> tuple[AttendanceSession, dict[str, object]]:
    settings = get_settings()
    employee = await require_self_employee(db, ctx)
    server_now = now or utcnow()
    organization = await db.get(Organization, employee.organization_id)
    if organization is None:
        raise RuntimeError("Organization not found")
    local_date = server_now.astimezone(ZoneInfo(organization.timezone)).date()
    active = duty = None
    if payload.event_type == "check_in":
        office_id, duty = await resolve_check_in_assignment(
            db, ctx, employee.id, local_date, server_now, payload.office_id
        )
    else:
        active = await get_open_record(db, ctx.organization_id, employee.id, on_date=local_date)
        await require_closed_break(db, active)
        if active and payload.office_id and payload.office_id != active.office_id:
            raise ConflictError("Gunakan lokasi absen masuk untuk absen pulang.")
        office_id = await require_accessible_office(
            db, ctx, employee.id, active.office_id if active else payload.office_id,
            duty_id=active.roster_assignment_id if active else None,
        )
    office = await db.get(Office, office_id)
    workday = (active.attendance_date if active else None) or (
        duty.duty_date if duty else server_now.astimezone(ZoneInfo(office.timezone)).date()
    )
    if payload.event_type == "check_in":
        await require_available_shift(db, ctx, employee.id, workday, duty, server_now)
    policy = await decision_policy(db, employee, office, workday, server_now, record=active, duty=duty)
    summary = None
    if policy.values.get("policy_versions") or policy.values.get("driver_location"):
        # Derive the display from the same duty and shift as the validation engine.
        # Keep the issued snapshot untouched for the submission integrity check.
        rules = dict(policy.values)
        window = await policy_window(db, employee, office, workday, server_now, duty, active, rules)
        start = window.window_start if window.kind == "flexible" else window.scheduled_start
        end = window.window_end if window.kind == "flexible" else window.scheduled_end
        first, last, closing = attendance_limits(window, rules)
        zone = ZoneInfo(office.timezone)
        unscheduled = time_exception(window, payload.event_type, server_now, rules) == "no_schedule_assignment"
        if unscheduled:
            require_unscheduled_policy(rules)
        point = rules.get("driver_location") or {}
        custom = point.get("mode") == "custom"
        lat, lon = (point.get("latitude"), point.get("longitude")) if custom else (office.latitude, office.longitude)
        summary = SessionPolicy(
            unscheduled=unscheduled,
            target_latitude=lat if rules["geofence_required"] else None,
            target_longitude=lon if rules["geofence_required"] else None,
            max_accuracy_meters=rules.get("max_gps_accuracy_meters"),
            name=rules["name"], office=office.name, workday=workday, assignment_id=rules.get("assignment_id"),
            start=start.astimezone(zone) if start else None,
            end=end.astimezone(zone) if end else None,
            timezone=office.timezone,
            radius_meters=rules["geofence_radius_meters"] if rules["geofence_required"] else None,
            grace_minutes=rules.get("shift_grace_minutes", rules["grace_period_minutes"]),
            biometric_required=rules["biometric_required"], allow_offline=rules["allow_offline_submission"] and bool(binding_id or not rules.get("driver_location")),
            offline_minutes=rules["offline_window_minutes"],
            needs_time_reason=bool(time_exception(window, payload.event_type, server_now, rules)),
            earliest_entry=first.astimezone(zone) if first else None,
            latest_entry=last.astimezone(zone) if last else None,
            latest_exit=closing.astimezone(zone) if closing else None,
        )
    token = secrets.token_urlsafe(32)
    bio_session_id = None
    bio_token = ""
    nonce = ""
    challenge_type = ""
    instruction = ""
    challenge_expires_at = server_now + timedelta(seconds=settings.attendance_session_ttl_seconds)
    biometric_required = bool(policy.values["biometric_required"])
    if biometric_required:
        if not settings.biometric_enabled or pipeline is None:
            raise ConflictError("Layanan verifikasi wajah tidak tersedia.")
        bio_session, bio_token, nonce = await biometric_verification.create_session(db, ctx, pipeline)
        bio_session_id = bio_session.id
        challenge_type = bio_session.challenge_type or ""
        instruction = CHALLENGES.get(challenge_type, "")
        challenge_expires_at = bio_session.challenge_expires_at
    else:
        # Non-biometric session for staging/policy-driven flows. No biometric secret is issued.
        nonce = secrets.token_urlsafe(16)
        bio_session_id = uuid4()

    # Expire old issued sessions for same employee/event to avoid unique active-session conflicts.
    await db.execute(
        update(AttendanceSession)
        .where(
            AttendanceSession.employee_id == employee.id,
            AttendanceSession.event_type == payload.event_type,
            AttendanceSession.status == "issued",
        )
        .values(status="cancelled", consumed_at=server_now)
    )
    session = AttendanceSession(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        office_id=office_id,
        policy_id=policy.policy_id,
        policy_snapshot=policy.as_dict() if policy.values.get("policy_versions") or policy.values.get("driver_location") else None,
        event_type=payload.event_type,
        status="issued",
        session_token_hash=hash_secret(token),
        biometric_verification_session_id=bio_session_id,
        expires_at=server_now + timedelta(seconds=settings.attendance_session_ttl_seconds),
    )
    db.add(session)
    await db.flush()
    await log_attendance_audit(
        db,
        organization_id=employee.organization_id,
        action="attendance.session_created",
        decision="info",
        actor_user_id=ctx.user.id,
        employee_id=employee.id,
        metadata={"event_type": payload.event_type, "biometric_required": biometric_required},
    )
    grant = None
    if binding_id and policy.values["allow_offline_submission"] and policy.values["offline_window_minutes"] > 0:
        grant = OfflineGrant(
            session_id=session.id, binding_id=binding_id, issued_at=server_now,
            capture_until=min(session.expires_at, challenge_expires_at),
            workday=workday, policy=policy.as_dict(),
            assignment_id=duty.id if duty else (active.roster_assignment_id if active else None),
        )
        db.add(grant)
        await db.flush()
    return session, {
        "offline_grant_required": binding_id is not None,
        "offline_grant_id": grant.id if grant else None,
        "policy": summary,
        "requires_selfie": bool(session.policy_snapshot and not biometric_required),
        "requires_gps_capture": bool(policy.values.get("driver_location") or (session.policy_snapshot and policy.values["geofence_required"])),
        "session_token": token,
        "verification_session_id": bio_session_id,
        "verification_session_token": bio_token,
        "nonce": nonce,
        "challenge_type": challenge_type,
        "challenge": nonce,
        "instruction": instruction,
        "expires_at": session.expires_at,
        "challenge_expires_at": challenge_expires_at,
    }


async def cancel_session(db: AsyncSession, session: AttendanceSession, *, now: datetime) -> None:
    session.status = "cancelled"
    session.consumed_at = now
    await db.flush()


async def cancel_employee_session(db: AsyncSession, ctx: TenantContext, session_id: UUID) -> None:
    employee = await require_self_employee(db, ctx)
    session = await get_attendance_session(db, ctx.organization_id, session_id)
    if session.employee_id != employee.id:
        raise NotFoundError("Attendance session not found")
    if session.status != "issued":
        raise ConflictError("Only an issued attendance session can be cancelled")
    await cancel_session(db, session, now=utcnow())
