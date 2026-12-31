from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel, ServiceLine


class ShiftMatrixShift(ORMModel):
    id: UUID
    name: str
    code: str
    start_time: time
    end_time: time
    crosses_midnight: bool
    break_duration_minutes: int
    paid_minutes: int
    active: bool


class ShiftMatrixRow(BaseModel):
    employee_id: UUID
    employee_number: str
    full_name: str
    position_name: str | None = None
    cells: dict[str, UUID | None]
    shift_ids: dict[str, list[UUID]] = Field(default_factory=dict)
    leave_types: dict[str, str] = Field(default_factory=dict)
    total_minutes: int
    overtime_minutes: int = 0
    leave_dates: list[date]
    warnings: dict[str, list[str]]


class ShiftMatrixKpi(BaseModel):
    total_employees: int
    total_minutes: int
    attendance_rate: float | None
    scheduled_past: int
    attended_past: int
    incomplete_employees: int
    review_employees: int


class MatrixDestination(BaseModel):
    id: UUID
    name: str
    service_line: ServiceLine


class MatrixCoverage(BaseModel):
    date: date
    shift_id: UUID
    service_line: ServiceLine
    destination_id: UUID | None
    destination_name: str | None
    required: int
    scheduled: int
    shortage: int
    critical: bool = False


class ShiftMatrixResponse(BaseModel):
    office_id: UUID
    office_name: str
    week_start: date
    week_end: date
    status: str
    published_at: datetime | None
    updated_at: datetime | None
    today: date
    affected_employees: int
    destinations: list[MatrixDestination] = Field(default_factory=list)
    follow_up: list[MatrixCoverage] = Field(default_factory=list)
    coverage: list[MatrixCoverage] = Field(default_factory=list)
    coverage_warnings: list[str] = Field(default_factory=list)
    shifts: list[ShiftMatrixShift]
    rows: list[ShiftMatrixRow]
    kpi: ShiftMatrixKpi
    total: int
    page: int
    page_size: int
    pages: int


class ShiftMatrixCellUpdate(BaseModel):
    office_id: UUID
    employee_id: UUID
    work_date: date
    shift_id: UUID | None = None
    shift_ids: list[UUID] | None = Field(default=None, max_length=8)
    clear: bool = False
    expected_updated_at: datetime | None = None

    @model_validator(mode="after")
    def validate_cell(self):
        if self.clear:
            if self.shift_ids or self.shift_id:
                raise ValueError("Sel kosong tidak dapat berisi shift.")
        elif self.shift_ids is not None:
            if self.shift_id or len(self.shift_ids) != len(set(self.shift_ids)):
                raise ValueError("Pilih template berbeda untuk setiap penugasan.")
        elif "shift_id" not in self.model_fields_set:
            raise ValueError("Pilih shift, OFF, atau kosongkan sel.")
        return self


class ShiftMatrixCellResponse(BaseModel):
    employee_id: UUID
    work_date: date
    shift_id: UUID | None
    shift_ids: list[UUID]
    clear: bool
    updated_at: datetime


class ShiftMatrixWeekRequest(BaseModel):
    office_id: UUID
    week_start: date


class ShiftMatrixGenerateRequest(ShiftMatrixWeekRequest):
    expected_updated_at: datetime | None = None
    search: str | None = Field(default=None, max_length=120)
    service_line: ServiceLine | None = None
    shift_id: UUID | None = None
    workdays: set[Literal[0, 1, 2, 3, 4, 5, 6]] = Field(default_factory=lambda: {0, 1, 2, 3, 4}, min_length=1, max_length=7)
    employee_ids: set[UUID] | None = Field(default=None, min_length=1, max_length=500)
    copy_previous: bool = False
    preview: bool = False
    expected_filled: int | None = Field(default=None, ge=0)


class ShiftMatrixPublishRequest(ShiftMatrixWeekRequest):
    expected_updated_at: datetime | None = None
    reason: str | None = Field(default=None, max_length=500)


class ShiftMatrixGenerateResponse(BaseModel):
    filled: int = Field(ge=0)


class ShiftMatrixPublishResponse(BaseModel):
    shortages: list[MatrixCoverage] = Field(default_factory=list)
    status: str
    request_id: UUID | None = None
    published_at: datetime | None


class PublishedShift(BaseModel):
    shift_id: UUID
    shift_name: str
    shift_code: str
    start_time: time
    end_time: time
    crosses_midnight: bool


class EmployeeCurrentShiftResponse(BaseModel):
    additional_shifts: list[PublishedShift] = Field(default_factory=list)
    work_date: date
    source: Literal["published_schedule", "assignment"]
    is_off: bool
    shift_id: UUID | None
    shift_name: str | None = None
    shift_code: str | None = None
    start_time: time | None = None
    end_time: time | None = None
    crosses_midnight: bool | None = None


class StaffingTarget(BaseModel):
    critical: bool = False
    service_line: ServiceLine
    shift_id: UUID
    destination_id: UUID | None = None
    minimum_people: int = Field(ge=1, le=1000)


class SchedulingPolicy(BaseModel):
    reserve_employee_ids: list[UUID] = Field(default_factory=list, max_length=500)
    minimum_rest_minutes: int = Field(default=0, ge=0, le=1440)
    travel_minutes: int = Field(default=0, ge=0, le=1440)
    max_daily_minutes: int = Field(default=1440, ge=1, le=1440)
    require_weekly_limit_approval: bool = False
    staffing_targets: list[StaffingTarget] = Field(default_factory=list, max_length=100)


class ShiftExceptionDecision(BaseModel):
    approved: bool
    reason: str = Field(min_length=3, max_length=500)


class TeamAssignmentChange(BaseModel):
    office_id: UUID
    assignment_id: UUID
    expected_employee_id: UUID
    expected_updated_at: datetime | None = None
    replacement_employee_id: UUID | None = None
    destination_id: UUID | None = None
    reason: str = Field(min_length=3, max_length=500)
