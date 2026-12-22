from datetime import date, datetime, time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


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
    total_minutes: int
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


class ShiftMatrixCellResponse(BaseModel):
    employee_id: UUID
    work_date: date
    shift_id: UUID | None


class ShiftMatrixWeekRequest(BaseModel):
    office_id: UUID
    week_start: date


class ShiftMatrixGenerateRequest(ShiftMatrixWeekRequest):
    search: str | None = Field(default=None, max_length=120)
    service_line: Literal["security", "cleaning", "manpower"] | None = None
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
    status: str
    request_id: UUID | None = None
    published_at: datetime | None


class EmployeeCurrentShiftResponse(BaseModel):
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
    service_line: Literal["security", "cleaning", "manpower"]
    shift_id: UUID
    destination_id: UUID | None = None
    minimum_people: int = Field(ge=1, le=1000)


class SchedulingPolicy(BaseModel):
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
