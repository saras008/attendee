import secrets
import uuid
from datetime import timedelta

from sqlalchemy import select, update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.repositories import biometrics
from app.biometrics.services._common import (
    consume_challenge, hash_secret, require_manageable_employee, require_self_employee,
    secrets_match, utcnow,
)
from app.biometrics.services.biometric_encryption import BiometricEncryptionService
from app.biometrics.services.privacy import require_consent
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.biometrics.schemas.enrollment import EnrollmentCaptureRequest
from app.core.config import get_settings
from app.core.exceptions import (
    AIServiceUnavailableError, ConflictError, ForbiddenError, NotFoundError, ValidationError,
)
from app.models.entities import (
    BiometricProfile, BiometricTemplate, Employee, FaceEnrollmentAttempt, FaceEnrollmentSession,
)
from app.permissions.context import TenantContext

ACTIVE_ENROLLMENT_STATUSES = ("awaiting_capture", "captured", "submitted", "pending_approval")


def _require_self_service_enabled() -> None:
    if not get_settings().biometric_self_enrollment_enabled:
        raise ForbiddenError("Self-service biometric enrollment is disabled")


async def _authorize_session(
    db: AsyncSession, ctx: TenantContext, session: FaceEnrollmentSession, *, self_service: bool,
) -> None:
    if not self_service:
        await require_manageable_employee(db, ctx, session.employee_id)
        return
    _require_self_service_enabled()
    employee = await require_self_employee(db, ctx)
    if session.employee_id != employee.id or session.initiated_by != ctx.user.id:
        raise NotFoundError("Enrollment session not found")


async def _revoke_pending_templates(db: AsyncSession, organization_id: uuid.UUID, employee_id: uuid.UUID):
    await db.execute(
        sql_update(BiometricTemplate)
        .where(
            BiometricTemplate.organization_id == organization_id,
            BiometricTemplate.employee_id == employee_id,
            BiometricTemplate.template_status == "pending",
        )
        .values(template_status="revoked", revoked_at=utcnow())
    )


async def create_session(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: uuid.UUID,
    pipeline: FaceProcessingPipeline,
) -> tuple[FaceEnrollmentSession, str, str]:
    employee = await require_manageable_employee(db, ctx, employee_id)
    return await _start_session(db, ctx, employee, pipeline)


async def create_self_session(
    db: AsyncSession,
    ctx: TenantContext,
    pipeline: FaceProcessingPipeline,
) -> tuple[FaceEnrollmentSession, str, str]:
    _require_self_service_enabled()
    employee = await require_self_employee(db, ctx)
    return await _start_session(db, ctx, employee, pipeline)


async def _start_session(
    db: AsyncSession,
    ctx: TenantContext,
    employee: Employee,
    pipeline: FaceProcessingPipeline,
) -> tuple[FaceEnrollmentSession, str, str]:
    settings = get_settings()
    employee_id = employee.id
    await require_consent(db, employee.organization_id, employee_id)
    in_progress = await db.scalar(
        select(FaceEnrollmentSession.id).where(
            FaceEnrollmentSession.organization_id == employee.organization_id,
            FaceEnrollmentSession.employee_id == employee_id,
            FaceEnrollmentSession.status.in_(ACTIVE_ENROLLMENT_STATUSES),
            FaceEnrollmentSession.expires_at > utcnow(),
        )
    )
    if in_progress:
        raise ConflictError("An active enrollment is already in progress for this employee")

    profile = await biometrics.get_profile(db, employee.organization_id, employee_id)
    if profile is None:
        profile = BiometricProfile(
            organization_id=employee.organization_id, employee_id=employee_id
        )
        db.add(profile)
        await db.flush()
    await _revoke_pending_templates(db, employee.organization_id, employee_id)

    challenge = pipeline.liveness.create_challenge(settings.biometric_challenge_ttl_seconds)
    session_token = secrets.token_urlsafe(32)
    now = utcnow()
    session = FaceEnrollmentSession(
        organization_id=employee.organization_id,
        employee_id=employee_id,
        initiated_by=ctx.user.id,
        session_token_hash=hash_secret(session_token),
        nonce_hash=hash_secret(challenge.nonce),
        challenge_hash=hash_secret(challenge.nonce),
        challenge_type=challenge.challenge_type,
        challenge_expires_at=challenge.expires_at,
        status="awaiting_capture",
        expires_at=now + timedelta(seconds=settings.biometric_session_ttl_seconds),
    )
    db.add(session)
    await db.flush()
    await biometrics.log_biometric_audit(
        db,
        organization_id=employee.organization_id,
        employee_id=employee_id,
        actor_user_id=ctx.user.id,
        action="enrollment.session_created",
        resource_id=session.id,
        result="success",
        metadata={"challenge_type": challenge.challenge_type},
    )
    return session, session_token, challenge.nonce


async def capture(
    db: AsyncSession,
    ctx: TenantContext,
    session_id: uuid.UUID,
    payload: EnrollmentCaptureRequest,
    pipeline: FaceProcessingPipeline,
    *,
    self_service: bool = False,
) -> tuple[FaceEnrollmentAttempt, bool]:
    settings = get_settings()
    session = await biometrics.get_enrollment_session(db, ctx.organization_id, session_id)
    if session is None:
        raise NotFoundError("Enrollment session not found")
    await _authorize_session(db, ctx, session, self_service=self_service)
    await require_consent(db, session.organization_id, session.employee_id)
    if not secrets_match(hash_secret(payload.session_token), session.session_token_hash):
        raise ValidationError("Invalid enrollment session token")
    if session.status != "awaiting_capture":
        raise ConflictError("Enrollment session is not awaiting capture")
    if session.expires_at <= utcnow():
        raise ValidationError("Enrollment session has expired")

    await consume_challenge(
        db, FaceEnrollmentSession, session_id,
        nonce=payload.nonce, challenge_type=session.challenge_type,
    )
    try:
        analysis = await pipeline.analyze(
            payload.frames,
            challenge_type=session.challenge_type,
            challenge_response=payload.challenge_response,
        )
    except (ValidationError, AIServiceUnavailableError) as exc:
        session.status = "consumed"
        reason = str(getattr(exc, "detail", exc))
        await biometrics.log_biometric_audit(
            db,
            organization_id=session.organization_id,
            employee_id=session.employee_id,
            actor_user_id=ctx.user.id,
            action="enrollment.capture",
            resource_id=session.id,
            result="failure",
            metadata={"rejection_reason": reason},
        )
        await db.flush()
        raise
    attempt = FaceEnrollmentAttempt(
        organization_id=session.organization_id,
        employee_id=session.employee_id,
        session_id=session.id,
        face_detection_status=analysis.detections[0].status,
        quality_status=analysis.quality.status,
        liveness_status=analysis.liveness.status,
        quality_score=analysis.quality.score,
        liveness_score=analysis.liveness.score,
        rejection_reason=analysis.rejection_reason,
        model_version=analysis.liveness.model_version,
    )
    db.add(attempt)

    if not analysis.accepted:
        session.status = "consumed"
        await biometrics.log_biometric_audit(
            db,
            organization_id=session.organization_id,
            employee_id=session.employee_id,
            actor_user_id=ctx.user.id,
            action="enrollment.capture",
            resource_id=session.id,
            result="failure",
            metadata={"rejection_reason": analysis.rejection_reason},
        )
        await db.flush()
        return attempt, False

    if analysis.embedding is None:
        raise ValidationError("Face embedding was not generated")
    template_id = uuid.uuid4()
    encryption = BiometricEncryptionService(settings)
    ciphertext, nonce, key_version = encryption.encrypt(
        analysis.embedding.vector,
        organization_id=session.organization_id,
        employee_id=session.employee_id,
        template_id=template_id,
    )
    template = BiometricTemplate(
        expires_at=await require_consent(db, session.organization_id, session.employee_id),
        id=template_id,
        organization_id=session.organization_id,
        employee_id=session.employee_id,
        biometric_profile_id=(
            await biometrics.require_profile(db, session.organization_id, session.employee_id)
        ).id,
        encrypted_embedding=ciphertext,
        embedding_nonce=nonce,
        encryption_key_version=key_version,
        model_name=analysis.embedding.model_name,
        model_version=analysis.embedding.model_version,
        embedding_dimension=analysis.embedding.dimension,
        template_status="pending",
        quality_score=analysis.quality.score,
    )
    db.add(template)
    await db.flush()

    attempt.template_id = template.id
    session.status = "captured"
    session.submitted_template_id = template.id
    profile = await biometrics.require_profile(db, session.organization_id, session.employee_id)
    profile.status = "active"
    profile.enrollment_status = "captured"
    await biometrics.log_biometric_audit(
        db,
        organization_id=session.organization_id,
        employee_id=session.employee_id,
        actor_user_id=ctx.user.id,
        action="enrollment.capture",
        resource_id=session.id,
        result="success",
        metadata={
            "quality_status": analysis.quality.status,
            "liveness_status": analysis.liveness.status,
            "model_version": analysis.embedding.model_version,
        },
    )
    await db.flush()
    return attempt, True


async def submit(
    db: AsyncSession,
    ctx: TenantContext,
    session_id: uuid.UUID,
    session_token: str,
    *,
    self_service: bool = False,
) -> tuple[FaceEnrollmentSession, bool]:
    settings = get_settings()
    session = await biometrics.get_enrollment_session(db, ctx.organization_id, session_id)
    if session is None:
        raise NotFoundError("Enrollment session not found")
    await _authorize_session(db, ctx, session, self_service=self_service)
    await require_consent(db, session.organization_id, session.employee_id)
    if not secrets_match(hash_secret(session_token), session.session_token_hash):
        raise ValidationError("Invalid enrollment session token")
    if session.status != "captured" or session.submitted_template_id is None:
        raise ConflictError("Enrollment session has no captured template")
    if session.expires_at <= utcnow():
        raise ValidationError("Enrollment session has expired")

    template = await biometrics.get_template(
        db, session.organization_id, session.submitted_template_id
    )
    if template is None or template.template_status != "pending":
        raise ConflictError("Captured template is unavailable")
    profile = await biometrics.require_profile(db, session.organization_id, session.employee_id)
    approval_required = settings.biometric_approval_required

    if approval_required:
        session.status = "pending_approval"
        profile.enrollment_status = "pending_approval"
        result = "review"
    else:
        await db.execute(
            sql_update(BiometricTemplate)
            .where(
                BiometricTemplate.organization_id == session.organization_id,
                BiometricTemplate.employee_id == session.employee_id,
                BiometricTemplate.template_status == "active",
            )
            .values(template_status="revoked", revoked_at=utcnow())
        )
        template.template_status = "active"
        profile.status = "active"
        profile.enrollment_status = "enrolled"
        profile.active_template_id = template.id
        session.status = "approved"
        session.completed_at = utcnow()
        result = "success"

    await biometrics.log_biometric_audit(
        db,
        organization_id=session.organization_id,
        employee_id=session.employee_id,
        actor_user_id=ctx.user.id,
        action="enrollment.submitted",
        resource_id=template.id,
        result=result,
        metadata={"approval_required": approval_required},
    )
    await db.flush()
    return session, approval_required


async def get_session(
    db: AsyncSession, ctx: TenantContext, session_id: uuid.UUID
) -> FaceEnrollmentSession:
    session = await biometrics.get_enrollment_session(db, ctx.organization_id, session_id)
    if session is None:
        raise NotFoundError("Enrollment session not found")
    await require_manageable_employee(db, ctx, session.employee_id)
    return session


async def self_status(db: AsyncSession, ctx: TenantContext) -> dict:
    employee = await require_self_employee(db, ctx)
    profile = await biometrics.get_profile(db, employee.organization_id, employee.id)
    template = await biometrics.active_template(db, employee.organization_id, employee.id)
    settings = get_settings()
    return {
        "biometric_enabled": settings.biometric_enabled,
        "enrollment_enabled": settings.biometric_enabled and settings.biometric_self_enrollment_enabled,
        "enrollment_status": profile.enrollment_status if profile else "not_enrolled",
        "has_active_template": template is not None,
    }
