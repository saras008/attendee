from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel


class RosterPostCreate(BaseModel):
    office_id: UUID
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50)
    service_line: str = Field(default="security", pattern="^(security|cleaning|manpower|other|driver)$")
    require_handover_for_checkout: bool = False
    status: str = Field(default="active", pattern="^(active|inactive|archived)$")
    metadata: dict = Field(default_factory=dict)


class RosterPostResponse(ORMModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    name: str
    code: str
    service_line: str
    require_handover_for_checkout: bool
    status: str
    metadata: dict = Field(default_factory=dict, alias="metadata_json")
    created_at: datetime


class RosterAssignmentCreate(BaseModel):
    office_id: UUID
    post_id: UUID
    employee_id: UUID
    shift_id: UUID | None = None
    service_line: str = Field(default="security", pattern="^(security|cleaning|manpower|other|driver)$")
    duty_date: date
    planned_start: datetime
    planned_end: datetime
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def validate_window(self):
        if self.planned_end <= self.planned_start:
            raise ValueError("planned_end must be after planned_start")
        return self


class RosterAssignmentResponse(ORMModel):
    employee_name: str | None = None
    id: UUID
    organization_id: UUID
    office_id: UUID
    post_id: UUID
    employee_id: UUID
    shift_id: UUID | None
    service_line: str
    duty_date: date
    planned_start: datetime
    planned_end: datetime
    status: str
    source: str
    bko_assignment_id: UUID | None
    notes: str | None
    created_at: datetime


class HandoverStatusResponse(ORMModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    post_id: UUID
    outgoing_assignment_id: UUID
    incoming_assignment_id: UUID | None
    incoming_employee_id: UUID | None
    status: str
    requested_at: datetime
    completed_at: datetime | None
    override_reason: str | None
    override_by: UUID | None
    override_role: str | None


class HandoverOverrideRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=1000)
    incoming_employee_id: UUID | None = None


class HandoverActionRequest(BaseModel):
    action: Literal["submit", "accept", "correct"]
    notes: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def check_notes(self):
        self.notes = self.notes.strip() or None if self.notes is not None else None
        if self.action == "correct" and self.notes is None:
            raise ValueError("Correction reason is required")
        return self


class HandoverVisitor(BaseModel):
    name: str
    checked_in_at: datetime


class HandoverCardResponse(BaseModel):
    assignment_id: UUID
    post_name: str
    outgoing_name: str
    incoming_name: str | None
    planned_end: datetime
    incoming_ready: bool
    required_for_checkout: bool
    status: str
    can_submit: bool
    can_respond: bool
    notes: str | None
    correction_reason: str | None
    visitors: list[HandoverVisitor]
    open_patrols: int
    incident_count: int


class BkoAssignmentCreate(BaseModel, extra="forbid"):
    office_id: UUID
    post_id: UUID
    replacement_employee_id: UUID
    replaces_employee_id: UUID | None = None
    shift_id: UUID | None = None
    duty_date: date
    planned_start: datetime
    planned_end: datetime
    reason: str = Field(min_length=3, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=100)

    @model_validator(mode="after")
    def validate_window(self):
        if self.planned_end <= self.planned_start:
            raise ValueError("planned_end must be after planned_start")
        return self


class BkoAssignmentResponse(ORMModel):
    id: UUID
    organization_id: UUID
    office_id: UUID
    post_id: UUID
    replaces_employee_id: UUID | None
    replacement_employee_id: UUID
    shift_id: UUID | None
    duty_date: date
    planned_start: datetime
    planned_end: datetime
    reason: str
    status: str
    idempotency_key: str
    created_by: UUID
    created_at: datetime
    duplicate: bool = False
