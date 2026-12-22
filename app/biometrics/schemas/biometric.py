from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.common import ORMModel


class BiometricStatusResponse(ORMModel):
    employee_id: UUID
    profile_status: str
    enrollment_status: str
    active_template_id: UUID | None
    model_name: str | None
    model_version: str | None
    quality_score: float | None
    expires_at: datetime | None
    revoked_at: datetime | None


class EnrollmentAttemptRecord(ORMModel):
    id: UUID
    face_detection_status: str
    quality_status: str
    liveness_status: str
    rejection_reason: str | None
    created_at: datetime


class EnrollmentDetailResponse(ORMModel):
    id: UUID
    employee_id: UUID
    organization_id: UUID
    status: str
    initiated_by: UUID
    submitted_template_id: UUID | None
    created_at: datetime
    completed_at: datetime | None
    attempts: list[EnrollmentAttemptRecord]


class EnrollmentListResponse(ORMModel):
    id: UUID
    employee_id: UUID
    organization_id: UUID
    status: str
    created_at: datetime
    completed_at: datetime | None


class ModelCatalogRecord(ORMModel):
    name: str
    version: str
    kind: str
    license_name: str
    embedding_dimension: int | None
    status: str
    calibration_status: str


class ModelInfoResponse(BaseModel):
    detector: str
    detector_version: str
    recognizer: str
    recognizer_version: str
    embedding_dimension: int
    liveness_method: str
    similarity_threshold: float
    threshold_calibrated: bool
    catalog: list[ModelCatalogRecord]


class ModelHealthResponse(BaseModel):
    status: str
    detector_available: bool | None
    recognizer_available: bool | None
    encryption_key_version: str | None
    encryption_key_versions: list[str] | None
    threshold_calibrated: bool | None
    active_templates: int | None


class BiometricServiceHealthSummary(BaseModel):
    status: str
    detector_available: bool | None
    recognizer_available: bool | None
    encryption_configured: bool | None
    threshold_calibrated: bool | None


class BiometricOrganizationOverview(BaseModel):
    organization_id: UUID
    organization_name: str
    service_type: str | None
    organization_status: str
    active_employees: int
    profile_status_counts: dict[str, int]
    enrollment_session_counts: dict[str, int]
    template_status_counts: dict[str, int]
    active_templates_past_expiry: int
    active_templates_without_expiry: int
    verification_status_counts_30d: dict[str, int]
    verification_attempts_30d: int
    last_verification_at: datetime | None
    audit_result_counts_30d: dict[str, int] | None
    audit_events_30d: int | None
    last_audit_at: datetime | None


class BiometricOverviewResponse(BaseModel):
    as_of: datetime
    period_days: int
    service_health: BiometricServiceHealthSummary
    organizations: list[BiometricOrganizationOverview]
