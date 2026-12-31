import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select, update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.repositories import biometrics
from app.biometrics.services._common import (
    hash_secret, require_self_employee, secrets_match, utcnow,
)
from app.biometrics.services.biometric_encryption import BiometricEncryptionService
from app.biometrics.services.face_verification import FaceVerificationService
from app.biometrics.services.privacy import allow_attempt
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.biometrics.schemas.verification import VerificationCaptureRequest
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import BiometricVerificationAttempt, BiometricVerificationSession
from app.permissions.context import (
    AUDITOR, HR_ADMIN, SUPER_ADMIN, TenantContext,
)


async def create_session(
    db: AsyncSession,
    ctx: TenantContext,
    pipeline: FaceProcessingPipeline,
) -> tuple[BiometricVerificationSession, str, str]:
    settings = get_settings()
    employee = await require_self_employee(db, ctx)
    await allow_attempt(db, employee.organization_id, employee.id)
    template = await biometrics.active_template(db, employee.organization_id, employee.id)
    if template is None:
        raise ConflictError("No active biometric template is available")

    challenge = pipeline.liveness.create_challenge(settings.biometric_challenge_ttl_seconds)
    session_token = secrets.token_urlsafe(32)
    now = utcnow()
    session = BiometricVerificationSession(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        session_token_hash=hash_secret(session_token),
        nonce_hash=hash_secret(challenge.nonce),
        challenge_hash=hash_secret(challenge.nonce),
        challenge_type=challenge.challenge_type,
        challenge_expires_at=challenge.expires_at,
        template_id=template.id,
        status="awaiting_capture",
        expires_at=now + timedelta(seconds=settings.biometric_session_ttl_seconds),
    )
    db.add(session)
    await db.flush()
    await biometrics.log_biometric_audit(
        db,
        organization_id=employee.organization_id,
        employee_id=employee.id,
        actor_user_id=ctx.user.id,
        action="verification.session_created",
        resource_id=session.id,
        result="success",
        metadata={"challenge_type": challenge.challenge_type},
    )
    return session, session_token, challenge.nonce


async def verify(
    db: AsyncSession,
    ctx: TenantContext,
    session_id: uuid.UUID,
    payload: VerificationCaptureRequest,
    pipeline: FaceProcessingPipeline,
    *, captured_at: datetime | None = None,
) -> BiometricVerificationAttempt:
    settings = get_settings()
    employee = await require_self_employee(db, ctx)
    await allow_attempt(db, employee.organization_id, employee.id)
    session = await biometrics.get_verification_session(db, ctx.organization_id, session_id)
    if session is None:
        raise NotFoundError("Verification session not found")
    if session.employee_id != employee.id:
        raise ForbiddenError("Verification session belongs to another employee")
    if not secrets_match(hash_secret(payload.session_token), session.session_token_hash):
        raise ValidationError("Invalid verification session token")

    now = utcnow()
    result = await db.execute(
        sql_update(BiometricVerificationSession)
        .where(
            BiometricVerificationSession.id == session.id,
            BiometricVerificationSession.organization_id == employee.organization_id,
            BiometricVerificationSession.employee_id == employee.id,
            BiometricVerificationSession.session_token_hash == session.session_token_hash,
            BiometricVerificationSession.status == "awaiting_capture",
            BiometricVerificationSession.challenge_hash == hash_secret(payload.nonce),
            BiometricVerificationSession.challenge_type == session.challenge_type,
            BiometricVerificationSession.challenge_expires_at > (captured_at or now),
            BiometricVerificationSession.challenge_consumed_at.is_(None),
            BiometricVerificationSession.expires_at > (captured_at or now),
            BiometricVerificationSession.consumed_at.is_(None),
        )
        .values(status="consumed", consumed_at=now, challenge_consumed_at=now)
    )
    if result.rowcount != 1:
        raise ValidationError("Verification session is invalid, expired, or already used")

    template = await biometrics.active_template(db, employee.organization_id, employee.id)
    if template is None or (session.template_id and template.id != session.template_id):
        raise ConflictError("Biometric template is no longer active")

    analysis = await pipeline.analyze(
        payload.frames,
        challenge_type=session.challenge_type,
        challenge_response=payload.challenge_response,
    )
    status = "rejected"
    score: float | None = None
    reason = analysis.rejection_reason
    if analysis.accepted and analysis.embedding is not None:
        encryption = BiometricEncryptionService(settings)
        enrolled = encryption.decrypt(
            bytes(template.encrypted_embedding),
            bytes(template.embedding_nonce),
            key_version=template.encryption_key_version,
            organization_id=template.organization_id,
            employee_id=template.employee_id,
            template_id=template.id,
        )
        decision = FaceVerificationService(settings).compare(analysis.embedding.vector, enrolled)
        status = decision.status
        score = decision.similarity_score
        reason = decision.rejection_reason

    attempt = BiometricVerificationAttempt(
        organization_id=employee.organization_id,
        employee_id=employee.id,
        verification_session_id=session.id,
        verification_status=status,
        similarity_score=score,
        liveness_status=analysis.liveness.status,
        liveness_score=analysis.liveness.score,
        model_version=analysis.embedding.model_version if analysis.embedding else None,
        rejection_reason=reason,
        created_at=now,
    )
    db.add(attempt)
    audit_result = "success" if status == "verified" else ("review" if status == "review_required" else "failure")
    await biometrics.log_biometric_audit(
        db,
        organization_id=employee.organization_id,
        employee_id=employee.id,
        actor_user_id=ctx.user.id,
        action="verification.completed",
        resource_id=attempt.id,
        result=audit_result,
        metadata={
            "verification_status": status,
            "liveness_status": analysis.liveness.status,
            "model_version": analysis.liveness.model_version,
        },
    )
    await db.flush()
    return attempt


async def list_attempts(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    employee_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> tuple[list[BiometricVerificationAttempt], int]:
    from app.repositories.base import paginate

    can_read_all = bool({SUPER_ADMIN, HR_ADMIN, AUDITOR} & ctx.roles)
    stmt = select(BiometricVerificationAttempt)
    if not can_read_all:
        if ctx.employee_id is None:
            raise ForbiddenError("Employee account required to read verification attempts")
        stmt = stmt.where(
            BiometricVerificationAttempt.organization_id == ctx.organization_id,
            BiometricVerificationAttempt.employee_id == ctx.employee_id,
        )
    else:
        if not ctx.is_super_admin:
            stmt = stmt.where(
                BiometricVerificationAttempt.organization_id.in_(ctx.organization_ids)
            )
        if organization_id is not None:
            if not ctx.can_access_organization(organization_id):
                raise ForbiddenError("Verification attempts are outside your organization scope")
            stmt = stmt.where(
                BiometricVerificationAttempt.organization_id == organization_id
            )
        if employee_id:
            stmt = stmt.where(BiometricVerificationAttempt.employee_id == employee_id)
    stmt = stmt.order_by(BiometricVerificationAttempt.created_at.desc())
    return await paginate(db, stmt, page, page_size)
