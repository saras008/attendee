from datetime import date, datetime, timezone
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, computed_field, field_validator, model_validator, StringConstraints

from app.core.timezones import DEFAULT_TIMEZONE
from app.schemas.common import ORMModel

EVENT_TYPES = Literal["check_in", "check_out"]
TEXT_TOKEN = Field(min_length=16, max_length=200)
IDEMPOTENCY = Field(min_length=8, max_length=100)
OutsideGeofenceReason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class AttendanceSessionCreate(BaseModel):
    event_type: EVENT_TYPES
    office_id: UUID | None = None


class CheckoutCorrection(BaseModel):
    actual_check_out: AwareDatetime
    reason: OutsideGeofenceReason
    evidence: OutsideGeofenceReason


class SessionPolicy(BaseModel):
    unscheduled: bool = False
    target_latitude: float | None = None
    target_longitude: float | None = None
    max_accuracy_meters: float | None = None
    name: str
    office: str
    workday: date
    assignment_id: UUID | None
    start: datetime | None
    end: datetime | None
    timezone: str
    radius_meters: int | None
    grace_minutes: int
    biometric_required: bool
    allow_offline: bool
    offline_minutes: int
    needs_time_reason: bool
    earliest_entry: datetime | None
    latest_entry: datetime | None
    latest_exit: datetime | None


class AttendanceSessionResponse(ORMModel):
    offline_grant_id: UUID | None = None
    offline_grant_required: bool = False
    policy: SessionPolicy | None = None
    requires_selfie: bool = False
    requires_gps_capture: bool = False
    id: UUID
    employee_id: UUID
    office_id: UUID
    event_type: str
    status: str
    session_token: str
    verification_session_id: UUID
    verification_session_token: str
    nonce: str
    challenge_type: str
    challenge: str
    instruction: str
    expires_at: datetime
    challenge_expires_at: datetime


class DirectUploadReference(BaseModel):
    event_uuid: UUID
    object_key: str = Field(min_length=1, max_length=1024)
    storage_profile_id: UUID
    byte_size: int = Field(ge=1, le=2 * 1024 * 1024)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")


class BiometricEvidence(BaseModel):
    session_token: str = TEXT_TOKEN
    nonce: str = TEXT_TOKEN
    challenge_response: str = Field(min_length=1, max_length=50)
    frames: list[str] = Field(default_factory=list, max_length=5)
    direct_uploads: list[DirectUploadReference] = Field(
        default_factory=list, max_length=5
    )

    @model_validator(mode="after")
    def require_capture_or_direct_upload(self) -> "BiometricEvidence":
        if not self.frames and not self.direct_uploads:
            raise ValueError("At least one biometric frame or direct upload is required")
        if self.frames and self.direct_uploads:
            raise ValueError("Biometric evidence must use either frames or direct uploads")
        return self


class EvidenceBase(BaseModel):
    session_id: UUID
    session_token: str = TEXT_TOKEN
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    gps_accuracy_meters: float = Field(gt=0, le=10_000)
    selfie_frame: str | None = Field(default=None, min_length=1, max_length=2800000)
    gps_captured_at: AwareDatetime | None = None
    is_mock_location: bool | None = None
    time_exception_reason: OutsideGeofenceReason | None = None
    device_timestamp: datetime
    idempotency_key: str = IDEMPOTENCY
    biometric_evidence: BiometricEvidence | None = None
    outside_geofence_reason: OutsideGeofenceReason | None = None
    client_event_id: str | None = Field(default=None, min_length=8, max_length=100)

    @field_validator("latitude", "longitude", "gps_accuracy_meters")
    @classmethod
    def finite_number(cls, value: float) -> float:
        import math

        if not math.isfinite(value):
            raise ValueError("Coordinate and accuracy values must be finite")
        return value


class CheckInRequest(EvidenceBase):
    pass


class CheckOutRequest(EvidenceBase):
    handover_override_reason: str | None = Field(default=None, min_length=3, max_length=1000)


class GeofenceEvidenceResponse(BaseModel):
    status: str
    distance_meters: float | None
    allowed_radius_meters: int
    gps_accuracy_meters: float
    reason: str | None = None


class BiometricEvidenceResponse(BaseModel):
    status: str
    verification_id: UUID | None
    rejection_reason: str | None
    liveness_status: str


class AttendanceSubmitResponse(BaseModel):
    attendance_id: UUID | None
    event_id: UUID | None
    attendance_status: str
    approval_status: str
    geofence: GeofenceEvidenceResponse
    biometric: BiometricEvidenceResponse
    late_minutes: int = 0
    early_departure_minutes: int = 0
    overtime_minutes: int = 0
    actual_work_minutes: int = 0
    exceptions: list[str] = Field(default_factory=list)
    duplicate: bool = False


class AttendanceLocationReview(BaseModel):
    event_type: str
    attempted_at: datetime
    distance_meters: float | None = None
    allowed_radius_meters: int | None = None
    gps_accuracy_meters: float | None = None
    employee_reason: str | None = None
    decision: str | None = None
    policy_action: str | None = None


class AttendanceRecordResponse(ORMModel):
    review_version: str | None = None
    requires_hr: bool | None = None
    can_decide: bool | None = None
    clarification: str | None = None
    organization_name: str | None = None
    service_line: str | None = None
    post_name: str | None = None
    office_timezone: str | None = None
    emergency_review: dict | None = None
    roster_assignment_id: UUID | None = None
    assignment_review_required: bool = False
    id: UUID
    organization_id: UUID
    employee_id: UUID
    employee_name: str | None = None
    employee_number: str | None = None
    shift_name: str | None = None
    office_id: UUID
    attendance_type: str
    status: str
    attendance_date: date | None
    scheduled_check_in: datetime | None
    scheduled_check_out: datetime | None
    checkout_deadline: datetime | None = None
    actual_check_in: datetime | None
    actual_check_out: datetime | None
    check_in_status: str | None
    check_out_status: str | None
    attendance_status: str
    late_minutes: int
    early_departure_minutes: int
    actual_work_minutes: int
    target_work_minutes: int | None = None
    applied_break_minutes: int | None = None
    applied_grace_minutes: int | None = None
    overtime_minutes: int
    approval_status: str
    exception_codes: list[str] = Field(default_factory=list)
    office_name: str | None = None
    location_review: AttendanceLocationReview | None = None
    latest_review_decision: str | None = None
    latest_review_comments: str | None = None
    latest_review_at: datetime | None = None
    occurred_at: datetime
    received_at: datetime | None = None

    @computed_field
    @property
    def work_shortfall_minutes(self) -> int | None:
        if (
            self.actual_check_out is None or self.actual_check_in is None
            or self.attendance_status in {"rejected", "cancelled"}
            or self.target_work_minutes is None
        ):
            return None
        return max(0, self.target_work_minutes - self.actual_work_minutes)

    @computed_field
    @property
    def verification_status(self) -> Literal["terverifikasi", "perlu_tinjauan", "ditolak", "bukti_tidak_lengkap"]:
        if self.status == "rejected" or self.latest_review_decision == "rejected":
            return "ditolak"
        if (
            self.approval_status == "pending"
            or self.status == "pending_review"
            or self.latest_review_decision == "review"
        ):
            return "perlu_tinjauan"
        if "missing_check_in" in self.exception_codes or "missing_check_out" in self.exception_codes:
            return "bukti_tidak_lengkap"
        return "terverifikasi"


class AttendanceEventResponse(ORMModel):
    id: UUID
    employee_id: UUID
    event_type: str
    event_timestamp: datetime
    server_received_at: datetime
    device_timestamp: datetime | None
    geofence_status: str
    biometric_status: str
    source: str
    sync_status: str | None
    rejection_reason: str | None


class BreakStartRequest(BaseModel):
    attendance_id: UUID
    idempotency_key: str = IDEMPOTENCY
    device_timestamp: datetime | None = None


class BreakEndRequest(BaseModel):
    break_id: UUID
    idempotency_key: str = IDEMPOTENCY
    device_timestamp: datetime | None = None


class AttendanceBreakResponse(ORMModel):
    id: UUID
    attendance_record_id: UUID
    started_at: datetime
    ended_at: datetime | None
    duration_minutes: int
    status: str


class SyncItem(BaseModel):
    grant_id: UUID | None = None
    signed_capture: str | None = Field(default=None, max_length=16_000_000)
    signature: str | None = Field(default=None, max_length=160)

    @model_validator(mode="before")
    @classmethod
    def unpack_signed_capture(cls, value):
        # Parse exactly the bytes signed by Android. No unsigned field overrides.
        if isinstance(value, dict) and "signed_capture" in value:
            import json
            if set(value) != {"grant_id", "signed_capture", "signature"} or not isinstance(value["signed_capture"], str):
                raise ValueError("Invalid signed envelope")
            body = json.loads(value["signed_capture"])
            if not isinstance(body, dict) or body.keys() & value.keys():
                raise ValueError("Invalid signed capture")
            return {**body, **value}
        return value

    client_event_id: str = Field(min_length=8, max_length=100)
    idempotency_key: str = IDEMPOTENCY
    event_type: EVENT_TYPES
    session_id: UUID
    session_token: str = TEXT_TOKEN
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    gps_accuracy_meters: float = Field(gt=0, le=10_000)
    selfie_frame: str | None = Field(default=None, min_length=1, max_length=2800000)
    gps_captured_at: AwareDatetime | None = None
    is_mock_location: bool | None = None
    time_exception_reason: OutsideGeofenceReason | None = None
    device_timestamp: datetime
    outside_geofence_reason: OutsideGeofenceReason | None = None
    biometric_evidence: BiometricEvidence | None = None

    @model_validator(mode="after")
    def normalize_legacy_timestamp(self):
        if self.device_timestamp.utcoffset() is None:
            if self.signed_capture is not None or self.grant_id is not None or self.signature is not None:
                raise ValueError("Signed captures require an explicit time zone")
            self.device_timestamp = self.device_timestamp.replace(tzinfo=timezone.utc)
        return self

    @field_validator("latitude", "longitude", "gps_accuracy_meters")
    @classmethod
    def finite_number(cls, value: float) -> float:
        import math

        if not math.isfinite(value):
            raise ValueError("Coordinate and accuracy values must be finite")
        return value


class SyncBatchRequest(BaseModel):
    batch_id: str = Field(min_length=8, max_length=100)
    items: list[SyncItem] = Field(min_length=1, max_length=50)


class SyncItemResult(BaseModel):
    client_event_id: str
    status: Literal["accepted", "pending_review", "rejected", "duplicate"]
    attendance_id: UUID | None = None
    event_id: UUID | None = None
    rejection_reason: str | None = None


class SyncBatchResponse(ORMModel):
    id: UUID
    batch_id: str
    employee_id: UUID
    received_at: datetime
    processing_status: str
    item_count: int
    results: list[SyncItemResult]


class CorrectionCreate(BaseModel):
    attendance_id: UUID
    reason: str = Field(min_length=5, max_length=1000)
    requested_change: dict[str, Any]


class CorrectionResponse(ORMModel):
    id: UUID
    employee_id: UUID
    attendance_record_id: UUID
    reason: str
    requested_change: dict[str, Any]
    approval_status: str
    rejection_reason: str | None
    created_at: datetime | None = None


class DecisionRequest(BaseModel):
    comments: str | None = Field(default=None, max_length=1000)


class AttendanceReviewRequest(BaseModel):
    review_version: str | None = Field(default=None, min_length=1, max_length=128)
    decision: Literal["approve", "reject"]
    comments: str | None = Field(default=None, max_length=1000)


class AttendanceExceptionResponse(ORMModel):
    id: UUID
    employee_id: UUID
    attendance_record_id: UUID | None
    code: str
    severity: str
    status: str
    details: dict[str, Any]
    created_at: datetime | None = None


class AttendanceAuditResponse(ORMModel):
    id: UUID
    action: str
    decision: str
    employee_id: UUID | None
    attendance_record_id: UUID | None
    created_at: datetime | None = None


class AttendanceApprovalResponse(ORMModel):
    id: UUID
    attendance_record_id: UUID
    approver_user_id: UUID
    approver_name: str | None = None
    approval_level: str
    decision: str
    comments: str | None
    created_at: datetime | None = None


class AttendanceLocationAudit(BaseModel):
    attempts: list[AttendanceLocationReview]
    decisions: list[AttendanceApprovalResponse]


class AttendanceSummaryResponse(BaseModel):
    total: int
    present: int
    late: int
    pending_review: int
    rejected: int
    approved: int
    average_work_minutes: int
    total_overtime_minutes: int


class AttendanceOverviewTrend(BaseModel):
    date: date
    label: str
    present: int
    late: int
    absent: int
    pending_review: int


class AttendanceOverviewGroup(BaseModel):
    id: UUID
    name: str
    records: int
    present: int
    late: int
    absent: int
    pending_review: int
    rejected: int


class AttendanceOverviewResponse(BaseModel):
    date_from: date
    date_to: date
    generated_at: datetime
    published_scheduled: int | None = None
    shift_not_started: int | None = None
    records: int
    present: int
    late: int
    absent: int
    pending_review: int
    rejected: int
    corrected: int
    pending_approvals: int
    missing_checkouts: int
    open_exceptions: int
    sync_batches_attention: int
    total_work_minutes: int
    total_overtime_minutes: int
    trends: list[AttendanceOverviewTrend] = Field(default_factory=list)
    organizations: list[AttendanceOverviewGroup] = Field(default_factory=list)
    offices: list[AttendanceOverviewGroup] = Field(default_factory=list)


class PolicyRules(BaseModel):
    geofence_required: bool = True
    outside_geofence_action: Literal["review", "reject"] = "review"
    biometric_required: bool = True
    liveness_required: bool = True
    geofence_radius_meters: int = Field(default=100, ge=1, le=10_000)
    allowed_early_checkin_minutes: int = Field(default=120, ge=0, le=1440)
    allowed_late_checkin_minutes: int = Field(default=120, ge=0, le=1440)
    grace_period_minutes: int = Field(default=10, ge=0, le=1440)
    allow_offline_submission: bool = False
    require_hr_approval: bool = False
    require_supervisor_approval: bool = False
    overtime_enabled: bool = False
    overtime_minimum_minutes: int = Field(default=30, ge=0, le=1440)
    maximum_daily_work_minutes: int = Field(default=720, ge=1, le=1440)
    allow_multiple_breaks: bool = False
    maximum_break_minutes: int = Field(default=60, ge=0, le=1440)
    timezone: str = Field(default=DEFAULT_TIMEZONE, min_length=1, max_length=60)


class VersionRules(PolicyRules, extra="forbid"):
    allow_unscheduled_attendance: bool = False
    outside_geofence_action: Literal["review", "reject"] = "reject"
    allowed_early_checkin_minutes: int = Field(default=60, ge=0, le=1440)
    max_gps_accuracy_meters: int = Field(default=50, ge=1)
    max_gps_age_seconds: int = Field(default=30, ge=1)
    detect_mock_location: bool = True
    early_checkout_grace_minutes: int = Field(default=0, ge=0, le=1440)
    allowed_late_checkout_minutes: int = Field(default=120, ge=0, le=1440)
    offline_window_minutes: int = Field(default=1440, ge=1, le=1440)


class PolicyDraft(BaseModel, extra="forbid"):
    description: str | None = Field(default=None, max_length=1000)
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=150)]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    office_id: UUID | None = None
    position_id: UUID | None = None
    effective_from: date
    effective_until: date | None = None
    rules: VersionRules = Field(default_factory=VersionRules)

    @model_validator(mode="after")
    def validate_scope(self):
        if self.position_id and not self.office_id:
            raise ValueError("Position requires an office")
        if self.effective_until and (not self.office_id or self.effective_until < self.effective_from):
            raise ValueError("Invalid end date for policy scope")
        return self


class PolicyPreview(BaseModel, extra="forbid"):
    on_date: date
    office_id: UUID
    position_id: UUID | None = None
    draft_ids: list[UUID] = Field(default_factory=list, max_length=3)


class AttendancePolicyBase(PolicyRules):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    office_id: UUID | None = None
    effective_from: date
    effective_until: date
    status: Literal["active", "inactive", "archived"] = "active"

    @field_validator("effective_until")
    @classmethod
    def valid_dates(cls, value: date, info):
        start = info.data.get("effective_from")
        if start and value < start:
            raise ValueError("effective_until must be on or after effective_from")
        return value


class AttendancePolicyCreate(AttendancePolicyBase):
    pass


class AttendancePolicyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern=r"^[A-Za-z0-9_-]+$")
    office_id: UUID | None = None
    geofence_required: bool | None = None
    outside_geofence_action: Literal["review", "reject"] | None = None
    biometric_required: bool | None = None
    liveness_required: bool | None = None
    geofence_radius_meters: int | None = Field(default=None, ge=1, le=10_000)
    allowed_early_checkin_minutes: int | None = Field(default=None, ge=0, le=1440)
    allowed_late_checkin_minutes: int | None = Field(default=None, ge=0, le=1440)
    grace_period_minutes: int | None = Field(default=None, ge=0, le=1440)
    allow_offline_submission: bool | None = None
    require_hr_approval: bool | None = None
    require_supervisor_approval: bool | None = None
    overtime_enabled: bool | None = None
    overtime_minimum_minutes: int | None = Field(default=None, ge=0, le=1440)
    maximum_daily_work_minutes: int | None = Field(default=None, ge=1, le=1440)
    allow_multiple_breaks: bool | None = None
    maximum_break_minutes: int | None = Field(default=None, ge=0, le=1440)
    timezone: str | None = Field(default=None, min_length=1, max_length=60)
    effective_from: date | None = None
    effective_until: date | None = None
    status: Literal["active", "inactive", "archived"] | None = None


class AttendancePolicyResponse(ORMModel):
    id: UUID
    organization_id: UUID
    office_id: UUID | None
    name: str
    code: str
    geofence_required: bool
    outside_geofence_action: Literal["review", "reject"]
    biometric_required: bool
    liveness_required: bool
    geofence_radius_meters: int
    allowed_early_checkin_minutes: int
    allowed_late_checkin_minutes: int
    grace_period_minutes: int
    allow_offline_submission: bool
    require_hr_approval: bool
    require_supervisor_approval: bool
    overtime_enabled: bool
    overtime_minimum_minutes: int
    maximum_daily_work_minutes: int
    allow_multiple_breaks: bool
    maximum_break_minutes: int
    timezone: str
    effective_from: date
    effective_until: date
    status: str
    office_name: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class CompanyHolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=1, max_length=150)
    source: Literal["public", "company"] = "company"
    status: Literal["active", "inactive"] = "active"


class CompanyHolidayResponse(ORMModel):
    id: UUID
    organization_id: UUID
    holiday_date: date
    name: str
    source: str
    status: str
    created_at: datetime | None = None


class LeaveAbsenceCreate(BaseModel):
    employee_id: UUID
    start_date: date
    end_date: date
    leave_type: str = Field(default="approved_leave", min_length=1, max_length=40)
    source: str = Field(default="external", min_length=1, max_length=40)
    external_reference: str | None = Field(default=None, min_length=1, max_length=100)
    status: Literal["approved", "cancelled"] = "approved"


class LeaveAbsenceResponse(ORMModel):
    id: UUID
    organization_id: UUID
    employee_id: UUID
    start_date: date
    end_date: date
    leave_type: str
    source: str
    external_reference: str | None
    status: str
    created_at: datetime | None = None


class EmergencyAttendance(BaseModel):
    employee_id: UUID
    assignment_id: UUID
    event_type: EVENT_TYPES
    event_time: AwareDatetime
    identity_check: Literal["employee_badge", "in_person_roster"]
    identity_verified: Literal[True]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
    evidence: Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=1000)]
    idempotency_key: str = IDEMPOTENCY
    recovered_capture: SyncItem | None = None


class DutyMatrixRow(BaseModel):
    employee_id: UUID
    employee_name: str | None
    employee_number: str | None
    records: list[AttendanceRecordResponse]
