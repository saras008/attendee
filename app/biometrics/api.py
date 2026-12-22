from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.schemas import (
    VerificationCaptureRequest,
    VerificationSessionResponse,
    VerificationSubmitResponse,
)
from app.biometrics.schemas.enrollment import (
    BiometricSelfStatusResponse,
    EnrollmentCaptureRequest,
    EnrollmentCaptureResponse,
    EnrollmentReviewResponse,
    EnrollmentSessionResponse,
    EnrollmentSubmitRequest,
    EnrollmentSubmitResponse,
)
from app.biometrics.services import biometric_administration, biometric_enrollment, biometric_verification
from app.biometrics.services.face_liveness import CHALLENGES
from app.biometrics.services.pipeline import FaceProcessingPipeline, get_face_pipeline
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AIServiceUnavailableError
from app.core.rate_limit import enforce_rate_limit
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context

router = APIRouter(prefix="/biometrics", tags=["Biometrics"])


async def _limit(ctx: TenantContext, action: str) -> None:
    settings = get_settings()
    await enforce_rate_limit(
        f"ratelimit:biometrics:{action}:{ctx.user.id}",
        settings.attendance_rate_limit_max,
        settings.attendance_rate_limit_window_seconds,
        fail_closed=True,
    )


def _required_pipeline(
    pipeline: FaceProcessingPipeline | None = Depends(get_face_pipeline),
) -> FaceProcessingPipeline:
    if pipeline is None:
        raise AIServiceUnavailableError("Verifikasi biometrik dinonaktifkan")
    return pipeline


@router.post(
    "/verification-sessions",
    response_model=VerificationSessionResponse,
    status_code=201,
    responses=RATE_LIMITED_RESPONSES,
)
async def create_verification_session(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline = Depends(_required_pipeline),
):
    await _limit(ctx, "verification_session")
    session, session_token, nonce = await biometric_verification.create_session(db, ctx, pipeline)
    await db.commit()
    return VerificationSessionResponse(
        id=session.id,
        employee_id=session.employee_id,
        status=session.status,
        session_token=session_token,
        challenge_type=session.challenge_type,
        challenge=session.challenge_type,
        instruction=CHALLENGES.get(session.challenge_type, ""),
        nonce=nonce,
        expires_at=session.expires_at,
        challenge_expires_at=session.challenge_expires_at,
    )


@router.post(
    "/verification-sessions/{session_id}/verify",
    response_model=VerificationSubmitResponse,
    responses=RATE_LIMITED_RESPONSES,
)
async def submit_verification(
    session_id: UUID,
    payload: VerificationCaptureRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline = Depends(_required_pipeline),
):
    await _limit(ctx, "verification_submit")
    attempt = await biometric_verification.verify(db, ctx, session_id, payload, pipeline)
    await db.commit()
    return VerificationSubmitResponse(
        verification_id=attempt.id,
        verification_status=attempt.verification_status,
        similarity_score=attempt.similarity_score,
        liveness_status=attempt.liveness_status,
        rejection_reason=attempt.rejection_reason,
        verified_at=attempt.created_at,
    )


def _enrollment_session_response(session, session_token: str, nonce: str) -> EnrollmentSessionResponse:
    return EnrollmentSessionResponse(
        id=session.id,
        employee_id=session.employee_id,
        status=session.status,
        session_token=session_token,
        challenge_type=session.challenge_type,
        challenge=session.challenge_type,
        instruction=CHALLENGES.get(session.challenge_type, ""),
        nonce=nonce,
        expires_at=session.expires_at,
        challenge_expires_at=session.challenge_expires_at,
    )


def _enrollment_capture_response(attempt, passed: bool) -> EnrollmentCaptureResponse:
    return EnrollmentCaptureResponse(
        attempt_id=attempt.id,
        face_detection_status=attempt.face_detection_status,
        quality_status=attempt.quality_status,
        liveness_status=attempt.liveness_status,
        quality_score=attempt.quality_score,
        liveness_score=attempt.liveness_score,
        rejection_reason=attempt.rejection_reason,
        model_version=attempt.model_version,
        passed=passed,
    )


def _enrollment_submit_response(session, approval_required: bool) -> EnrollmentSubmitResponse:
    return EnrollmentSubmitResponse(
        enrollment_id=session.id,
        employee_id=session.employee_id,
        status=session.status,
        approval_required=approval_required,
        template_id=session.submitted_template_id,
    )


@router.get("/me/status", response_model=BiometricSelfStatusResponse)
async def get_my_biometric_status(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    return await biometric_enrollment.self_status(db, ctx)


@router.post(
    "/me/enrollment-sessions",
    response_model=EnrollmentSessionResponse,
    status_code=201,
    responses=RATE_LIMITED_RESPONSES,
)
async def create_my_enrollment_session(
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline = Depends(_required_pipeline),
):
    await _limit(ctx, "self_enrollment_session")
    session, session_token, nonce = await biometric_enrollment.create_self_session(db, ctx, pipeline)
    await db.commit()
    return _enrollment_session_response(session, session_token, nonce)


@router.post(
    "/me/enrollment-sessions/{session_id}/capture",
    response_model=EnrollmentCaptureResponse,
    responses=RATE_LIMITED_RESPONSES,
)
async def capture_my_enrollment(
    session_id: UUID,
    payload: EnrollmentCaptureRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
    pipeline: FaceProcessingPipeline = Depends(_required_pipeline),
):
    await _limit(ctx, "self_enrollment_capture")
    attempt, passed = await biometric_enrollment.capture(
        db, ctx, session_id, payload, pipeline, self_service=True
    )
    await db.commit()
    return _enrollment_capture_response(attempt, passed)


@router.post(
    "/me/enrollment-sessions/{session_id}/submit",
    response_model=EnrollmentSubmitResponse,
    responses=RATE_LIMITED_RESPONSES,
)
async def submit_my_enrollment(
    session_id: UUID,
    payload: EnrollmentSubmitRequest,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    await _limit(ctx, "self_enrollment_submit")
    session, approval_required = await biometric_enrollment.submit(
        db, ctx, session_id, payload.session_token, self_service=True
    )
    await db.commit()
    return _enrollment_submit_response(session, approval_required)


@router.post(
    "/enrollment-sessions/{session_id}/approve",
    response_model=EnrollmentReviewResponse,
)
async def approve_enrollment(
    session_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    session = await biometric_administration.approve(db, ctx, session_id)
    await db.commit()
    return _enrollment_review_response(session)


@router.post(
    "/enrollment-sessions/{session_id}/reject",
    response_model=EnrollmentReviewResponse,
)
async def reject_enrollment(
    session_id: UUID,
    ctx: TenantContext = Depends(get_tenant_context),
    db: AsyncSession = Depends(get_db),
):
    session = await biometric_administration.reject(db, ctx, session_id)
    await db.commit()
    return _enrollment_review_response(session)


def _enrollment_review_response(session) -> EnrollmentReviewResponse:
    return EnrollmentReviewResponse(
        enrollment_id=session.id,
        employee_id=session.employee_id,
        status=session.status,
        template_id=session.submitted_template_id,
    )
