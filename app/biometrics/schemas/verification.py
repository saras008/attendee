from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class VerificationSessionResponse(ORMModel):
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


class VerificationCaptureRequest(BaseModel):
    session_token: str = Field(min_length=16, max_length=200)
    nonce: str = Field(min_length=16, max_length=200)
    challenge_response: str = Field(min_length=1, max_length=50)
    frames: list[str] = Field(min_length=1, max_length=5)


class VerificationSubmitResponse(ORMModel):
    verification_id: UUID
    verification_status: str
    similarity_score: float | None
    liveness_status: str
    rejection_reason: str | None
    verified_at: datetime


class VerificationAttemptResponse(ORMModel):
    id: UUID
    employee_id: UUID
    organization_id: UUID
    verification_status: str
    similarity_score: float | None
    liveness_status: str
    model_version: str | None
    rejection_reason: str | None
    created_at: datetime
