from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel

TEXT_LIMIT = Field(min_length=16, max_length=200)


class EnrollmentSessionCreate(BaseModel):
    employee_id: UUID


class EnrollmentSessionResponse(ORMModel):
    id: UUID
    employee_id: UUID
    status: str
    session_token: str
    challenge_type: str
    challenge: str
    instruction: str
    nonce: str
    expires_at: datetime
    challenge_expires_at: datetime


class BiometricSelfStatusResponse(BaseModel):
    biometric_enabled: bool
    enrollment_enabled: bool
    enrollment_status: str
    has_active_template: bool


class EnrollmentSessionStatusResponse(ORMModel):
    id: UUID
    employee_id: UUID
    status: str
    challenge_type: str
    instruction: str
    expires_at: datetime
    challenge_expires_at: datetime | None
    completed_at: datetime | None


class EnrollmentCaptureRequest(BaseModel):
    session_token: str = TEXT_LIMIT
    nonce: str = TEXT_LIMIT
    challenge_response: str = Field(min_length=1, max_length=50)
    frames: list[str] = Field(min_length=1, max_length=5)


class EnrollmentCaptureResponse(ORMModel):
    attempt_id: UUID
    face_detection_status: str
    quality_status: str
    liveness_status: str
    quality_score: float | None
    liveness_score: float | None
    rejection_reason: str | None
    model_version: str | None
    passed: bool


class EnrollmentReviewResponse(ORMModel):
    enrollment_id: UUID
    employee_id: UUID
    status: str
    template_id: UUID | None


class EnrollmentSubmitRequest(BaseModel):
    session_token: str = TEXT_LIMIT


class EnrollmentSubmitResponse(ORMModel):
    enrollment_id: UUID
    employee_id: UUID
    status: str
    approval_required: bool
    template_id: UUID | None
