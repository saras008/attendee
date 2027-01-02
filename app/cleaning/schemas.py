from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import AliasChoices, BaseModel, Field, field_validator, model_validator

from app.schemas.common import ORMModel


class CleaningChecklistItem(BaseModel):
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
    label: str = Field(min_length=1, max_length=180)
    required: bool = True

    @field_validator("code", "label", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value


class CleaningAreaCreate(BaseModel):
    office_id: UUID
    code: str = Field(min_length=1, max_length=50, pattern=r"^[A-Za-z0-9._-]+$")
    name: str = Field(min_length=1, max_length=150)
    parent_area_id: UUID | None = None
    is_floor: bool = False
    workers_required: int = Field(default=1, ge=1, le=20)
    inspection_required: bool = False
    floor_label: str | None = Field(default=None, max_length=80)
    instruction: str | None = Field(default=None, max_length=2000)
    checklist_items: list[CleaningChecklistItem] = Field(default_factory=list, max_length=100)
    is_priority: bool = False

    @field_validator("code", "name", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value

    @field_validator("floor_label", "instruction", mode="before")
    @classmethod
    def strip_optional_text(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_unique_checklist_codes(self):
        codes = [item.code for item in self.checklist_items]
        if len(codes) != len(set(codes)):
            raise ValueError("Checklist item codes must be unique")
        return self


class CleaningAreaUpdate(CleaningAreaCreate):
    status: Literal["active", "inactive"] | None = None
    expected_checklist_version: int = Field(ge=1)


class CleaningAreaResponse(ORMModel):
    qr_enabled: bool = False
    id: UUID
    organization_id: UUID
    office_id: UUID
    code: str
    name: str
    parent_area_id: UUID | None = None
    is_floor: bool = False
    workers_required: int = 1
    inspection_required: bool = False
    floor_label: str | None
    instruction: str | None
    checklist_items: list[CleaningChecklistItem]
    checklist_version: int
    is_priority: bool
    status: str
    created_at: datetime


class CleaningAreaAssignmentCreate(BaseModel):
    cleaning_area_id: UUID
    roster_assignment_id: UUID
    planned_start: datetime
    planned_end: datetime
    sequence: int = Field(default=0, ge=0, le=1000)
    supervisor_employee_id: UUID | None = None
    instruction_override: str | None = Field(default=None, max_length=2000)

    @field_validator("instruction_override", mode="before")
    @classmethod
    def strip_instruction(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_window(self):
        if self.planned_end <= self.planned_start:
            raise ValueError("planned_end must be after planned_start")
        if self.planned_start.tzinfo is None or self.planned_end.tzinfo is None:
            raise ValueError("planned_start and planned_end must include a timezone")
        return self


class CleaningAreaAssignmentResponse(ORMModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    cleaning_area_id: UUID
    roster_assignment_id: UUID
    planned_start: datetime
    planned_end: datetime
    sequence: int
    supervisor_employee_id: UUID | None
    instruction_override: str | None
    status: str
    created_at: datetime
    employee_id: UUID | None = None
    employee_name: str | None = None
    employee_number: str | None = None
    supervisor_name: str | None = None
    checklist_version: int
    replaced_at: datetime | None = None
    replaces_assignment_id: UUID | None = None


class CleaningChecklistSubmission(BaseModel):
    area_qr: str | None = Field(default=None, min_length=1, max_length=128)
    damaged_qr: str | None = Field(default=None, min_length=5, max_length=200)
    area_assignment_id: UUID
    completed_item_codes: list[str] = Field(max_length=100)
    note: str | None = Field(default=None, max_length=2000)
    photo_base64: str | None = None
    photo_phase: Literal["before", "after"] | None = None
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
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value


class CleaningPhotoSubmission(CleaningChecklistSubmission):
    submitted_by: UUID
    photo_captured_at: datetime | None = None
    completed_item_codes: list[str] = Field(default_factory=list, max_length=0)
    photo_phase: Literal["before", "after"]

    @model_validator(mode="after")
    def require_photo(self):
        if bool(self.photo_base64) == bool(self.photo_object_key):
            raise ValueError("Provide exactly one photo attachment")
        return self


class CleaningMaterialNote(BaseModel):
    area_assignment_id: UUID
    note: str = Field(min_length=1, max_length=4000)
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("note", mode="before")
    @classmethod
    def strip_note(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Material note must not be blank")
        return value


class CleaningLocationIssueCreate(BaseModel):
    report_id: UUID
    description: str = Field(min_length=1, max_length=3000)
    priority: Literal["low", "normal", "high"] = "normal"

    @field_validator("description", mode="before")
    @classmethod
    def strip_description(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value


class CleaningIssueCreate(BaseModel):
    area_assignment_id: UUID
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=3000)
    priority: Literal["low", "normal", "high"] = "normal"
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
    idempotency_key: str = Field(min_length=8, max_length=100)

    @field_validator("title", "description", mode="before")
    @classmethod
    def strip_required_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        value = value.strip()
        if not value:
            raise ValueError("Value must not be blank")
        return value


class CleaningInspectionCreate(BaseModel):
    rubric_version: int | None = None
    failed_codes: list[str] | None = Field(default=None, max_length=100)
    area_assignment_id: UUID
    score: int = Field(ge=0, le=100)
    notes: str | None = Field(default=None, max_length=3000)
    idempotency_key: str = Field(min_length=8, max_length=100)
    checklist_activity_id: UUID | None = None
    decision: Literal["accepted", "rework"] | None = None
    rework_item_codes: list[str] = Field(default_factory=list, max_length=100)
    rework_photo_phases: list[Literal["before", "after"]] = Field(default_factory=list, max_length=2)
    hr_approval: bool = False

    @field_validator("notes", mode="before")
    @classmethod
    def strip_notes(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def validate_decision(self):
        if bool(self.decision) != bool(self.checklist_activity_id):
            raise ValueError("An inspection decision requires a checklist")
        if self.rework_photo_phases and (self.decision != "rework" or len(set(self.rework_photo_phases)) != len(self.rework_photo_phases)):
            raise ValueError("Photo phases must be unique and require a rework decision")
        if self.rework_item_codes and self.decision != "rework":
            raise ValueError("Rework items require a rework decision")
        if len(set(self.rework_item_codes)) != len(self.rework_item_codes):
            raise ValueError("Rework items must be unique")
        if self.hr_approval and not self.decision:
            raise ValueError("HR approval requires a decision")
        if self.decision == "rework" and not self.notes:
            raise ValueError("A rework note is required")
        return self


class CleaningIssueUpdate(BaseModel):
    status: Literal["acknowledged", "resolved"]
    resolution_note: str | None = Field(default=None, max_length=2000)

    @field_validator("resolution_note", mode="before")
    @classmethod
    def strip_resolution_note(cls, value: object) -> object:
        return value.strip() or None if isinstance(value, str) else value

    @model_validator(mode="after")
    def resolved_requires_note(self):
        if self.status == "resolved" and not (self.resolution_note or "").strip():
            raise ValueError("A resolution note is required")
        return self


class CleaningActivityResponse(ORMModel):
    @field_validator("payload")
    @classmethod
    def public_payload(cls, value):
        return {k: v for k, v in value.items() if k != "_request_digest"}

    area_name: str | None = None
    id: UUID
    organization_id: UUID
    area_assignment_id: UUID
    activity_type: str
    status: str
    payload: dict
    actor_user_id: UUID
    idempotency_key: str
    resolved_by: UUID | None
    resolved_at: datetime | None
    resolution_note: str | None
    created_at: datetime
    photo_url: str | None = None
    has_photo: bool = False
    photo_expired: bool = False
    actor_name: str | None = None
    handled_by_name: str | None = None
    duplicate: bool = False


class PackageMember(BaseModel):
    employee_id: UUID
    name: str
    is_lead: bool


class CleaningDashboardAssignment(BaseModel):
    qr_digest: str | None = None
    photos_required: bool = False
    id: UUID
    members: list[PackageMember] = Field(default_factory=list)
    workers_required: int = 1
    inspection_required: bool = False
    parent_area_id: UUID | None = None
    parent_area_name: str | None = None
    roster_assignment_id: UUID
    cleaning_area_id: UUID
    area_code: str
    area_name: str
    floor_label: str | None
    office_id: UUID | None = None
    shift_id: UUID | None = None
    office_name: str
    duty_date: date
    planned_start: datetime
    planned_end: datetime
    area_planned_start: datetime
    area_planned_end: datetime
    shift_name: str | None
    supervisor_name: str | None
    instruction: str | None
    checklist_items: list[CleaningChecklistItem]
    checklist_version: int = 1
    sequence: int = 0
    replaced_at: datetime | None = None
    replaces_assignment_id: UUID | None = None
    completed_item_codes: list[str]
    required_checklist_count: int
    completed_required_count: int
    checklist_complete: bool
    open_issue_count: int
    latest_inspection_score: int | None
    checklist_activity_id: UUID | None = None
    inspection_status: Literal["not_ready", "pending", "awaiting_hr", "accepted", "rework"] = "not_ready"
    inspection_notes: str | None = None
    rework_item_codes: list[str] = Field(default_factory=list)


class CleaningTeamMember(BaseModel):
    roster_assignment_id: UUID | None
    employee_id: UUID
    employee_name: str
    office_name: str
    shift_name: str | None
    planned_start: datetime | None
    planned_end: datetime | None
    status: str
    check_in: datetime | None
    check_out: datetime | None


class CleaningDashboardResponse(BaseModel):
    duty_date: date
    floor_progress: list[dict] = Field(default_factory=list)
    assignments: list[CleaningDashboardAssignment]
    assigned_area_count: int
    completed_area_count: int
    open_issue_count: int
    latest_inspection_score: int | None
    team_members: list[CleaningTeamMember] = Field(default_factory=list)
    has_scheduled_roster: bool = False


class CleaningReportResponse(BaseModel):
    date_from: date
    date_to: date
    assigned_area_count: int
    completed_area_count: int
    checklist_submissions: int
    material_notes: int
    open_issues: int
    resolved_issues: int
    inspections: int
    average_inspection_score: float | None


class PublishedAreaAssignmentCreate(BaseModel):
    cleaning_area_id: UUID
    employee_id: UUID
    coworker_ids: list[UUID] = Field(default_factory=list, max_length=19)
    shift_id: UUID
    duty_date: date
    planned_start: datetime | None = None
    planned_end: datetime | None = None

    @model_validator(mode="after")
    def validate_times(self):
        if (self.planned_start is None) != (self.planned_end is None):
            raise ValueError("Provide both planned times or omit both to use the shift")
        if self.planned_start is not None and self.planned_end is not None:
            if self.planned_start.utcoffset() is None or self.planned_end.utcoffset() is None:
                raise ValueError("Planned times must include a timezone")
            if self.planned_end <= self.planned_start:
                raise ValueError("End must be after start")
        return self


class ChangePackageMembers(BaseModel):
    lead_employee_id: UUID
    coworker_ids: list[UUID] = Field(default_factory=list, max_length=19)
    expected_employee_ids: list[UUID] = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=3, max_length=500)


class ShiftBoardWorker(BaseModel):
    id: UUID
    name: str
    shift_id: UUID
    shift_name: str
    planned_start: datetime
    planned_end: datetime
    on_leave: bool


class ShiftBoardAssignment(BaseModel):
    rubric: dict | None = None
    run_group: UUID | None = None
    occurrence: int = 0
    id: UUID
    members: list[PackageMember] = Field(default_factory=list)
    workers_required: int = 1
    inspection_required: bool = False
    parent_area_id: UUID | None = None
    parent_area_name: str | None = None
    area_id: UUID
    employee_id: UUID
    employee_name: str
    shift_id: UUID | None
    planned_start: datetime
    planned_end: datetime
    work_status: Literal["not_started", "in_progress", "completed"]
    completed_required: int
    required: int
    on_leave: bool
    sequence: int
    roster_assignment_id: UUID
    replaced_at: datetime | None = None
    replaces_assignment_id: UUID | None = None


    checklist_activity_id: UUID | None = None
    inspection_status: Literal["not_ready", "pending", "awaiting_hr", "accepted", "rework"] = "not_ready"
    inspection_notes: str | None = None
    rework_item_codes: list[str] = Field(default_factory=list)
    checklist_items: list[CleaningChecklistItem] = Field(default_factory=list)
    completed_item_codes: list[str] = Field(default_factory=list)
    submitted_note: str | None = None


class CleaningShiftBoard(BaseModel):
    timezone: str
    published: bool
    areas: list[CleaningAreaResponse]
    workers: list[ShiftBoardWorker]
    assignments: list[ShiftBoardAssignment]
    floors: list[dict] = Field(default_factory=list)
    pending_packages: list[dict] = Field(default_factory=list)

 
class ChangeCleaningAssignment(BaseModel):
    expected_sequence: int = Field(ge=0, le=1000)
    expected_roster_assignment_id: UUID
    sequence: int = Field(ge=0, le=1000)
    employee_id: UUID | None = None
    shift_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=500)


class CopyCleaningAssignments(BaseModel):
    office_id: UUID
    source_date: date
    target_date: date
    shift_id: UUID
    preview: bool = True
    expected_plan: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.source_date >= self.target_date:
            raise ValueError("Source date must precede the target date")
        return self


class CleaningReviewPolicy(BaseModel):
    require_hr_for_priority: bool = False
