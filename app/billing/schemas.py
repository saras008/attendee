from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field


class BillingRow(BaseModel):
    key: str
    service_line: str | None = None
    office_id: str | None = None
    office_name: str | None = None
    label: str
    subtitle: str | None = None
    scheduled: int = 0
    present: int = 0
    bko: int = 0
    alpha: int = 0
    sick: int = 0
    izin: int = 0
    regular_hours: float = 0
    overtime_hours: float = 0
    sla_pct: float = 0
    status: str = "draft"


class BillingSummary(BaseModel):
    scheduled: int = 0
    present: int = 0
    bko: int = 0
    alpha: int = 0
    sick: int = 0
    izin: int = 0
    regular_hours: float = 0
    overtime_hours: float = 0
    sla_pct: float = 0


class BillingRunCreateRequest(BaseModel):
    period_start: date
    period_end: date
    office_id: UUID | None = None
    service_line: Literal["security", "cleaning", "manpower", "other"] | None = None
    idempotency_key: str = Field(min_length=8, max_length=100)
    note: str | None = Field(default=None, max_length=1000)


class BillingRunDecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=1000)


class BillingRunResponse(BaseModel):
    id: UUID
    organization_id: UUID
    office_id: UUID | None
    service_line: str | None
    period_start: date
    period_end: date
    status: str
    idempotency_key: str
    generated_by: UUID
    generated_at: datetime
    approved_by: UUID | None = None
    approved_at: datetime | None = None
    rejected_by: UUID | None = None
    rejected_at: datetime | None = None
    decision_note: str | None = None
    summary: BillingSummary
    rows: list[BillingRow]
    filters: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
