import secrets
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from zoneinfo import ZoneInfo

from app.attendance.repositories import get_attendance_session, get_open_record, require_accessible_office, resolve_check_in_office
from app.attendance.schemas import AttendanceSessionCreate
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.policy import resolve_policy
from app.biometrics.services import biometric_verification
from app.biometrics.services._common import hash_secret, utcnow
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.models.entities import AttendanceSession, Organization
from app.permissions.context import TenantContext
from app.biometrics.services._common import require_self_employee
from app.biometrics.services.face_liveness import CHALLENGES


async def create_session(
    db: AsyncSession,
    ctx: TenantContext,
    payload: AttendanceSessionCreate,
    pipeline: FaceProcessingPipeline | None,
    *,
    now: datetime | None = None,
) -> tuple[AttendanceSession, dict[str, object]]:
    settings = get_settings()
    employee = await require_self_employee(db, ctx)
    server_now = now or utcnow()
    organization = await db.get(Organization, employee.organization_id)
    if organization is None:
        raise RuntimeError("Organization not found")
    local_date = server_now.astimezone(ZoneInfo(organization.timezone)).date()
    if payload.event_type == "check_in":
        office_id = await resolve_check_in_office(db, ctx, employee.id, local_date, server_now, payload.office_id)
    else:
        active = await get_open_record(db, ctx.organization_id, employee.id, on_date=local_date)
        if active and payload.office_id and payload.office_id != active.office_id:
            raise ConflictError("Gunakan lokasi absen masuk untuk absen pulang.")
        office_id = await require_accessible_office(db, ctx, employee.id, active.office_id if active else payload.office_id)
    policy = await resolve_policy(
        db, organization_id=employee.organization_id, office_id=office_id, on_date=local_date,
        now=server_now,
    )
    token = secrets.token_urlsafe(32)
    bio_session_id = None
    bio_token = ""
    nonce = ""
    challenge_type = ""
    instruction = ""
    challenge_expires_at = server_now + timedelta(seconds=settings.attendance_session_ttl_seconds)
    biometric_required = bool(policy.biometric_required and settings.biometric_enabled)
    if biometric_required:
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
        policy_id=policy.id,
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
    return session, {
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
