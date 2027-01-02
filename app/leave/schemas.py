from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class LeaveTypeResponse(BaseModel):
    code: str
    name: str
    annual_quota_days: int | None


class LeaveRequestCreate(BaseModel):
    leave_type: str = Field(pattern="^(annual|sick|permission)$")
    start_date: date
    end_date: date
    reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _check_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        return self


class LeaveDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)


class LeaveRequestResponse(ORMModel):
    id: UUID
    employee_id: UUID
    leave_type: str
    start_date: date
    end_date: date
    days: int
    reason: str | None
    status: str
    decided_at: datetime | None
    decision_note: str | None
    employee_name: str | None = None
    review_stage: Literal["supervisor", "hr"] | None = None
    can_decide: bool = False
    can_receive_sick_proof: bool = False
    sick_received_at: datetime | None = None
    can_cancel: bool = False
    is_own_request: bool = False
    has_supervisor: bool = False
    supervisor_reviewed_at: datetime | None = None
    supervisor_note: str | None = None


class LeaveBalanceResponse(BaseModel):
    year: int
    annual_quota_days: int
    used_days: int
    pending_days: int
    remaining_days: int
    quota_basis: Literal["full_year", "prorated", "employment_not_started"] = "full_year"


class CompanyHolidayResponse(ORMModel):
    id: UUID
    holiday_date: date
    name: str
    source: str
