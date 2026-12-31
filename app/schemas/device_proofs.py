from datetime import datetime
from uuid import UUID
from typing import Annotated

from pydantic import BaseModel, Field, UUID4

from app.biometrics.schemas.verification import VerificationCaptureRequest


class ApkEvidence(BaseModel):
    signals: str = Field(max_length=2048)
    signal_signature: str = Field(max_length=128)
    chain: list[Annotated[str, Field(max_length=12288)]] = Field(default_factory=list, max_length=8)
    key_signature: str | None = Field(default=None, max_length=128)


class Signature(BaseModel):
    play_integrity_token: str | None = Field(default=None, max_length=16384, repr=False, exclude=True)
    apk: ApkEvidence | None = None
    challenge_id: UUID
    signature: str = Field(max_length=128)
    capture: VerificationCaptureRequest | None = None


class Installation(BaseModel):
    model: str | None = Field(default=None, max_length=80)
    os_version: str | None = Field(default=None, max_length=40)
    app_version: str | None = Field(default=None, max_length=40)
    installation_id: UUID4
    public_key: str = Field(max_length=160)
    proof: Signature | None = None


class RegistrationCapture(BaseModel):
    session_token: str
    nonce: str
    challenge_type: str
    instruction: str


class Challenge(BaseModel):
    play_integrity_requested: bool = False
    apk_evidence_requested: bool = False
    operation: str
    challenge_id: UUID
    signing_bytes: str
    expires_at: datetime
    registration: RegistrationCapture | None = None


class ReplacementStatus(BaseModel):
    request_id: UUID
    kind: str
    state: str
    expires_at: datetime
