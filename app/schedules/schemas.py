from datetime import date, datetime, time
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.timezones import DEFAULT_TIMEZONE
from app.schemas.common import ORMModel

CODE_PATTERN = r"^[A-Z0-9_-]+$"
STATUS_PATTERN = r"^(active|inactive|archived)$"
SCHEDULE_TYPE_PATTERN = r"^(fixed|rotating|flexible)$"


class WorkScheduleDayCreate(BaseModel):
    weekday: int = Field(ge=0, le=6)
    is_working_day: bool = True
    start_time: time | None = None
    end_time: time | None = None
    break_duration_minutes: int = Field(default=0, ge=0, le=1440)
    grace_period_minutes: int = Field(default=0, ge=0, le=1440)


class WorkScheduleCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)
    schedule_type: str = Field(pattern=SCHEDULE_TYPE_PATTERN)
    timezone: str = Field(default=DEFAULT_TIMEZONE, min_length=1, max_length=60)
    effective_from: date
    effective_until: date
    required_minutes: int = Field(default=480, ge=1, le=1440)
    core_start_time: time | None = None
    core_end_time: time | None = None
    window_start_time: time | None = None
    window_end_time: time | None = None
    status: str = Field(default="active", pattern=STATUS_PATTERN)
    days: list[WorkScheduleDayCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.effective_until < self.effective_from:
            raise ValueError("effective_until must be on or after effective_from")
        weekdays = [day.weekday for day in self.days]
        if len(weekdays) != len(set(weekdays)):
            raise ValueError("duplicate weekday in schedule days")
        return self


class WorkScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern=CODE_PATTERN)
    status: str | None = Field(default=None, pattern=STATUS_PATTERN)
    timezone: str | None = Field(default=None, min_length=1, max_length=60)
    effective_from: date | None = None
    effective_until: date | None = None
    required_minutes: int | None = Field(default=None, ge=1, le=1440)
    core_start_time: time | None = None
    core_end_time: time | None = None
    window_start_time: time | None = None
    window_end_time: time | None = None


class ShiftCopy(BaseModel):
    source_office_id: UUID
    shift_ids: list[UUID] = Field(min_length=1, max_length=100)
    office_ids: list[UUID] = Field(min_length=1, max_length=100)
    preview: bool = True


class ShiftCreate(BaseModel):
    office_id: UUID | None = None
    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)
    start_time: time
    end_time: time
    crosses_midnight: bool = False
    break_duration_minutes: int = Field(default=0, ge=0, le=1440)
    inherit_grace: bool = True
    grace_period_minutes: int = Field(default=0, ge=0, le=1440)
    status: str = Field(default="active", pattern=STATUS_PATTERN)

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value):
        return value.upper() if isinstance(value, str) else value


class ShiftUpdate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern=CODE_PATTERN)
    start_time: time | None = None
    end_time: time | None = None
    crosses_midnight: bool | None = None
    break_duration_minutes: int | None = Field(default=None, ge=0, le=1440)
    inherit_grace: bool | None = None
    grace_period_minutes: int | None = Field(default=None, ge=0, le=1440)
    status: str | None = Field(default=None, pattern=STATUS_PATTERN)

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, value):
        return value.upper() if isinstance(value, str) else value


class ShiftRotationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern=CODE_PATTERN)
    cycle_length_days: int = Field(ge=1, le=366)
    effective_from: date
    effective_until: date
    status: str = Field(default="active", pattern=STATUS_PATTERN)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_until < self.effective_from:
            raise ValueError("effective_until must be on or after effective_from")
        return self


class ShiftRotationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern=CODE_PATTERN)
    cycle_length_days: int | None = Field(default=None, ge=1, le=366)
    effective_from: date | None = None
    effective_until: date | None = None
    status: str | None = Field(default=None, pattern=STATUS_PATTERN)


class ShiftRotationItemCreate(BaseModel):
    position: int = Field(ge=0, le=365)
    shift_id: UUID


class EmployeeScheduleAssignmentCreate(BaseModel):
    schedule_id: UUID
    effective_from: date
    effective_until: date

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_until < self.effective_from:
            raise ValueError("effective_until must be on or after effective_from")
        return self


class EmployeeShiftAssignmentCreate(BaseModel):
    office_id: UUID
    shift_id: UUID
    effective_from: date
    effective_until: date

    @model_validator(mode="after")
    def validate_dates(self):
        if self.effective_until < self.effective_from:
            raise ValueError("effective_until must be on or after effective_from")
        return self


class WorkScheduleDayResponse(ORMModel):
    id: UUID
    organization_id: UUID
    schedule_id: UUID
    weekday: int
    is_working_day: bool
    start_time: time | None
    end_time: time | None
    break_duration_minutes: int
    grace_period_minutes: int


class WorkScheduleResponse(ORMModel):
    id: UUID
    organization_id: UUID
    name: str
    code: str
    schedule_type: str
    timezone: str
    effective_from: date
    effective_until: date
    required_minutes: int
    core_start_time: time | None
    core_end_time: time | None
    window_start_time: time | None
    window_end_time: time | None
    status: str
    created_at: datetime
    updated_at: datetime
    days: list[WorkScheduleDayResponse] = Field(default_factory=list)
    assignment_count: int = 0


class ShiftResponse(ORMModel):
    office_id: UUID
    id: UUID
    organization_id: UUID
    name: str
    code: str
    start_time: time
    end_time: time
    crosses_midnight: bool
    break_duration_minutes: int
    inherit_grace: bool
    grace_period_minutes: int
    status: str
    created_at: datetime
    updated_at: datetime


class ShiftListItemResponse(ShiftResponse):
    assigned_employee_count: int = 0


class ShiftReferenceSummary(BaseModel):
    type: str
    count: int


class ShiftDetailResponse(ShiftListItemResponse):
    references: list[ShiftReferenceSummary] = Field(default_factory=list)


class ShiftRotationItemResponse(ORMModel):
    id: UUID
    organization_id: UUID
    rotation_id: UUID
    shift_id: UUID
    position: int
    shift_name: str | None = None


class ShiftRotationResponse(ORMModel):
    id: UUID
    organization_id: UUID
    name: str
    code: str
    cycle_length_days: int
    effective_from: date
    effective_until: date
    status: str
    created_at: datetime
    updated_at: datetime
    items: list[ShiftRotationItemResponse] = Field(default_factory=list)
    item_count: int = 0
    assignment_count: int = 0


class EmployeeScheduleAssignmentResponse(ORMModel):
    id: UUID
    organization_id: UUID
    employee_id: UUID
    schedule_id: UUID
    effective_from: date
    effective_until: date
    assigned_by: UUID | None
    created_at: datetime


class EmployeeShiftAssignmentResponse(ORMModel):
    office_id: UUID | None
    id: UUID
    organization_id: UUID
    employee_id: UUID
    shift_id: UUID
    effective_from: date
    effective_until: date
    assigned_by: UUID | None
    created_at: datetime


# Short aliases used by callers that do not prefix schedule models with "Work".
ScheduleCreate = WorkScheduleCreate
ScheduleUpdate = WorkScheduleUpdate
ScheduleResponse = WorkScheduleResponse
RotationCreate = ShiftRotationCreate
RotationUpdate = ShiftRotationUpdate
RotationResponse = ShiftRotationResponse
RotationItemCreate = ShiftRotationItemCreate
RotationItemResponse = ShiftRotationItemResponse
