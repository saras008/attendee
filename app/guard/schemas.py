from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator
from app.schemas.common import ORMModel


class GuardCheckpointFields(BaseModel):
    office_id: UUID
    post_id: UUID | None = None
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=80)
    verification_method: Literal["qr_gps", "qr_primary"] = "qr_gps"
    indoor_reference: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geofence_radius_meters: int = Field(default=50, ge=10, le=500)


class GuardCheckpointCreate(GuardCheckpointFields):
    qr_token: str = Field(min_length=8, max_length=256)
    nfc_token: str | None = Field(default=None, min_length=4, max_length=256)
    requires_scan_photo: bool = False


class GuardCheckpointDraftCreate(GuardCheckpointFields):
    reference_photo_base64: str = Field(min_length=1, max_length=3_000_000)


class GuardCheckpointDraftApproval(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class GuardCheckpointUpdate(BaseModel):
    reason: str | None = Field(default=None, max_length=500)
    requires_scan_photo: bool | None = None
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=80)
    qr_token: str | None = Field(default=None, min_length=8, max_length=256)
    verification_method: Literal["qr_gps", "qr_primary"] | None = None
    indoor_reference: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geofence_radius_meters: int | None = Field(default=None, ge=10, le=500)
    status: Literal["active", "inactive"] | None = None


class CheckpointLabelRequest(BaseModel):
    token: str = Field(min_length=8, max_length=256)


class PatrolPattern(BaseModel):
    office_id: UUID
    source_date: date
    source_shift_id: UUID
    target_date: date
    target_shift_id: UUID

    @model_validator(mode="after")
    def different_target(self):
        if (self.source_date, self.source_shift_id) == (self.target_date, self.target_shift_id):
            raise ValueError("Pilih tanggal atau shift tujuan yang berbeda")
        return self


class PatrolPatternCopy(PatrolPattern):
    workers: dict[UUID, UUID | None] = Field(min_length=1, max_length=100)
    preview_token: str = Field(min_length=64, max_length=64)


class GuardCheckpointResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    post_id: UUID | None
    name: str
    code: str
    field_draft: bool = False
    requires_scan_photo: bool = False
    verification_method: Literal["qr_gps", "qr_primary"] = "qr_gps"
    indoor_reference: str | None = Field(default=None, max_length=200)
    latitude: float | None
    longitude: float | None
    geofence_radius_meters: int
    status: str
    created_at: datetime


class PatrolRouteCreate(BaseModel):
    office_id: UUID
    status: Literal["draft", "active"] = "active"
    code: str = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)


class PatrolRouteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    status: Literal["active", "archived"] | None = None


class PatrolRouteResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    code: str
    name: str
    description: str | None
    status: str
    checkpoint_count: int = 0
    created_at: datetime


class PatrolRouteCheckpointItem(BaseModel):
    checkpoint_id: UUID
    position: int = Field(ge=0, le=1000)


class PatrolRouteCheckpointReplace(BaseModel):
    items: list[PatrolRouteCheckpointItem] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_unique(self):
        ids = [item.checkpoint_id for item in self.items]
        positions = [item.position for item in self.items]
        if len(ids) != len(set(ids)) or len(positions) != len(set(positions)):
            raise ValueError("Checkpoint ids and positions must be unique")
        return self


class PatrolRouteCheckpointResponse(BaseModel):
    position: int
    checkpoint: GuardCheckpointResponse


class PatrolRouteAssignmentCreate(BaseModel):
    route_id: UUID
    employee_id: UUID | None = None
    duty_date: date
    shift_id: UUID | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None

    @model_validator(mode="after")
    def validate_window(self):
        if self.employee_id is None and self.shift_id is None:
            raise ValueError("Pilih shift untuk putaran tanpa petugas")
        if (self.planned_start is None) != (self.planned_end is None):
            raise ValueError("Isi jam mulai dan selesai sekaligus")
        if self.planned_start and self.planned_end:
            if self.planned_start.utcoffset() is None or self.planned_end.utcoffset() is None:
                raise ValueError("Jam putaran harus memiliki zona waktu")
            if self.planned_end <= self.planned_start:
                raise ValueError("Jam selesai harus setelah jam mulai")
        return self


class PatrolReassignment(BaseModel):
    employee_id: UUID
    expected_employee_id: UUID | None
    reason: str = Field(min_length=3, max_length=500)


class PatrolPostDutyCreate(BaseModel):
    office_id: UUID
    post_id: UUID
    employee_id: UUID
    shift_id: UUID
    duty_date: date
    planned_start: datetime | None = None
    planned_end: datetime | None = None


class PatrolRouteAssignmentResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    route_id: UUID
    employee_id: UUID | None
    route_name: str
    route_code: str
    employee_name: str | None
    employee_number: str | None
    roster_assignment_id: UUID | None = None
    duty_date: date
    created_at: datetime
    shift_id: UUID | None = None
    reassignment_history: list[dict] = Field(default_factory=list)
    checkpoint_total: int = 0
    scanned_count: int = 0
    skipped_count: int = 0
    finalized_at: datetime | None = None
    planned_start: datetime | None = None
    planned_end: datetime | None = None


class SecurityScheduleOptionResponse(BaseModel):
    employee_id: UUID
    employee_number: str
    full_name: str
    position_name: str
    shift_id: UUID
    shift_name: str
    start_time: time
    end_time: time
    crosses_midnight: bool = False


class VisitorLogCreate(BaseModel):
    vehicle: str | None = Field(None, min_length=1, max_length=24)
    badge: str | None = Field(None, min_length=1, max_length=24)
    admission: Literal["host", "supervisor"] | None = None
    model_config = ConfigDict(str_strip_whitespace=True)

    office_id: UUID
    visitor_name: str = Field(min_length=1, max_length=150)
    phone: str | None = Field(default=None, max_length=50)
    company: str | None = Field(default=None, max_length=150)
    purpose: str = Field(min_length=1, max_length=500)
    host_employee_id: UUID | None = None
    host_name: str | None = Field(default=None, max_length=150)
    request_id: UUID | None = None
    note: str | None = Field(default=None, max_length=1000)


class VisitorLogResponse(ORMModel):
    vehicle: str | None = None
    badge: str | None = None
    admission: str | None = None
    id: UUID
    organization_id: UUID
    office_id: UUID
    visitor_name: str
    phone: str | None
    company: str | None
    purpose: str
    host_employee_id: UUID | None
    host_name: str | None = None
    note: str | None
    checked_in_at: datetime
    checked_out_at: datetime | None


class VisitorSiteResponse(BaseModel):
    id: UUID
    name: str
    can_record: bool


class PatrolRouteSkipCreate(BaseModel):
    route_assignment_id: UUID
    checkpoint_id: UUID
    reason: Literal["not_scanned", "access_blocked", "safety", "other", "technical"] = "not_scanned"
    note: str | None = Field(default=None, max_length=1000)


class PatrolRouteSkipResponse(BaseModel):
    id: UUID
    route_assignment_id: UUID
    checkpoint_id: UUID
    checkpoint_name: str = ""
    reason: str
    note: str | None
    created_at: datetime


class PatrolCheckpointProgress(BaseModel):
    id: UUID
    name: str
    code: str
    position: int
    status: Literal["scanned", "skipped", "missing"]
    reason: str | None = None
    note: str | None = None


class PatrolAssignmentProgress(BaseModel):
    assignment_id: UUID
    checkpoints: list[PatrolCheckpointProgress]
    preview_token: str
    finalized_at: datetime | None = None
    finalized_by: UUID | None = None


class PatrolRouteFinalizeRequest(BaseModel):
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")


class PatrolRouteFinalizeResponse(BaseModel):
    route_assignment_id: UUID
    recorded_skip_count: int
    skipped_checkpoint_ids: list[UUID] = Field(default_factory=list)


class MyPatrolRouteResponse(BaseModel):
    assignment_id: UUID
    planned_start: datetime | None = None
    planned_end: datetime | None = None
    finalized_at: datetime | None = None
    route: PatrolRouteResponse
    duty_date: date
    checkpoints: list[PatrolRouteCheckpointResponse] = Field(default_factory=list)
    skipped: list[PatrolRouteSkipResponse] = Field(default_factory=list)
    scanned_checkpoint_ids: list[UUID] = Field(default_factory=list)


class PatrolScanRequest(BaseModel):
    route_assignment_id: UUID | None = None
    checkpoint_id: UUID
    scan_method: Literal["qr", "nfc"]
    scan_token: str = Field(min_length=4, max_length=256)
    finding_status: Literal["normal", "anomaly", "incident"]
    note: str | None = Field(default=None, max_length=2000)
    photo_base64: str | None = None
    photo_object_key: str | None = Field(
        default=None, validation_alias=AliasChoices("photo_object_key", "object_key")
    )
    photo_storage_profile_id: UUID | None = Field(
        default=None,
        validation_alias=AliasChoices(
            "photo_storage_profile_id", "storage_profile_id"
        ),
    )
    photo_byte_size: int | None = Field(
        default=None,
        ge=1,
        le=2 * 1024 * 1024,
        validation_alias=AliasChoices("photo_byte_size", "byte_size"),
    )
    photo_sha256: str | None = Field(
        default=None,
        pattern="^[a-f0-9]{64}$",
        validation_alias=AliasChoices("photo_sha256", "sha256"),
    )
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    gps_accuracy_meters: float | None = Field(default=None, gt=0, le=10000)
    scanned_at: datetime
    idempotency_key: str = Field(min_length=8, max_length=100)


class PatrolScanResponse(BaseModel):
    route_assignment_id: UUID | None = None
    id: UUID
    checkpoint_id: UUID
    office_id: UUID
    employee_id: UUID
    scan_method: str
    finding_status: str
    verification_status: str = "gps_verified"
    geofence_status: str
    distance_meters: float | None
    scanned_at: datetime
    duplicate: bool = False


class PatrolScanListItem(BaseModel):
    id: UUID
    assignment_id: UUID | None = None
    duty_date: date | None = None
    timezone: str | None = None
    after_duty_date: bool = False
    checkpoint_id: UUID
    checkpoint_code: str
    checkpoint_name: str
    office_id: UUID
    office_name: str | None = None
    employee_id: UUID
    employee_name: str
    scan_method: str
    finding_status: str
    incident_status: Literal["open", "in_progress", "resolved"] | None = None
    incident_priority: Literal["normal", "urgent"] | None = None
    verification_status: str = "gps_verified"
    geofence_status: str
    distance_meters: float | None
    note: str | None
    photo_url: str | None = None
    photo_expired: bool = False
    has_photo: bool = False
    scanned_at: datetime


class IncidentTriageRequest(BaseModel):
    status: Literal["open", "in_progress", "resolved"]
    priority: Literal["normal", "urgent"]


class TeamStatusItem(BaseModel):
    employee_id: UUID
    employee_name: str
    route_name: str
    finalized: bool
    scan_count: int
    incident_count: int
    last_scanned_at: datetime | None
    checkpoint_count: int = 0
    completed_checkpoint_count: int = 0
    skipped_checkpoint_count: int = 0


class TeamAttendanceItem(BaseModel):
    employee_id: UUID
    employee_name: str
    office_id: UUID
    office_name: str
    shift_name: str
    start_time: time
    end_time: time
    status: Literal["not_checked_in", "checked_in", "checked_out", "pending_review"]
    check_in: datetime | None
    check_out: datetime | None


SOS_EVENT_TYPES = Literal["panic", "medical", "threat", "fire", "intrusion", "other"]
SOS_STATUSES = Literal["open", "acknowledged", "responding", "on_scene", "resolved", "cancelled", "false_alarm"]


class SosEventRequest(BaseModel):
    office_id: UUID | None = None
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    gps_accuracy_meters: float = Field(gt=0, le=10000)
    note: str | None = Field(default=None, max_length=2000)
    event_type: SOS_EVENT_TYPES = "panic"
    triggered_at: datetime
    idempotency_key: str = Field(min_length=8, max_length=100)


class SosEventActionRequest(BaseModel):
    action: Literal["acknowledge", "responding", "on_scene", "resolve", "cancel", "false_alarm"]
    reason: str | None = Field(default=None, max_length=2000)
    pin: str | None = Field(default=None, min_length=4, max_length=32)


class SosEventResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID | None
    employee_id: UUID
    status: str
    severity: str
    event_type: str = "panic"
    note: str | None = None
    latitude: float
    longitude: float
    gps_accuracy_meters: float
    triggered_at: datetime
    acknowledged_at: datetime | None = None
    acknowledged_by: UUID | None = None
    resolved_at: datetime | None = None
    resolved_by: UUID | None = None
    resolution_note: str | None = None
    timeline: list[dict] = Field(default_factory=list)
    duplicate: bool = False


class CommandNotificationResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID | None
    notification_type: str
    priority: str
    title: str
    body: str
    resource_type: str | None
    resource_id: UUID | None
    payload: dict
    created_at: datetime
    acknowledged_at: datetime | None


class PatrolScanReview(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=3, max_length=500)
