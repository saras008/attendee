from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class AttendanceEvidenceResponse(ORMModel):
    id: UUID
    attendance_record_id: UUID | None
    attendance_event_id: UUID | None
    artifact_type: str
    content_type: str
    byte_size: int
    captured_at: datetime
    server_received_at: datetime
    latitude: float | None
    longitude: float | None
    gps_accuracy_meters: float | None
    office_name_snapshot: str | None
    post_name_snapshot: str | None
    watermark: dict = Field(validation_alias="watermark_json")
    retention_expires_at: datetime | None


class AttendanceEvidenceAccessResponse(BaseModel):
    evidence: AttendanceEvidenceResponse
    download_url: str | None = None
    download_path: str | None = None  # local-dev only; never raw object access in S3 mode
