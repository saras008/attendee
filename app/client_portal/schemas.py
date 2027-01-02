from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ServiceLine as ContractServiceLine

ServiceLine = Literal["security", "cleaning", "manpower"]


class ClientPortalService(BaseModel):
    code: ServiceLine
    label: str


class ClientPortalSite(BaseModel):
    office_id: UUID
    office_name: str
    service_lines: list[ServiceLine] = Field(default_factory=list)


class ClientPortalOnDutyItem(BaseModel):
    employee_id: UUID
    employee_name: str
    employee_code: str | None = None
    service_line: ServiceLine | None = None
    service_line_source: Literal["assignment", "employee"] | None = None
    post_name: str | None = None
    office_id: UUID
    office_name: str
    shift_label: str | None = None
    check_in_at: datetime | None = None
    status: str
    late: bool = False
    evidence_available: bool = False


class ClientPortalPatrolLogItem(BaseModel):
    id: UUID
    time: datetime
    office_id: UUID
    office_name: str
    service_line: ServiceLine = "security"
    location: str | None = None
    status: str
    detail: str
    resolution: str | None = None


class ClientPortalRosterItem(BaseModel):
    id: UUID
    office_id: UUID
    office_name: str
    service_line: ServiceLine
    post_name: str
    employee_name: str
    employee_code: str | None = None
    planned_start: datetime
    planned_end: datetime
    status: str


class ClientPortalBillingRow(BaseModel):
    office_id: UUID
    office_name: str
    service_line: ServiceLine
    scheduled: int = 0
    present: int = 0
    bko: int = 0
    alpha: int = 0
    sick: int = 0
    izin: int = 0
    regular_hours: float = 0
    overtime_hours: float = 0
    sla_pct: float = 0


class ClientPortalBillingReport(BaseModel):
    id: UUID
    period_start: date
    period_end: date
    rows: list[ClientPortalBillingRow] = Field(default_factory=list)


class ClientPortalSummary(BaseModel):
    generated_at: datetime
    site_count: int
    on_duty_count: int
    expected_count: int
    late_count: int
    incident_count: int


class ClientPortalServiceMetrics(BaseModel):
    need: int = 0
    filled: int = 0
    shortfall: int = 0
    replacement_bko: int = 0
    estimated: bool = False
    verified_outputs: int = 0
    coverage_pct: float | None = None
    service_line: ServiceLine
    scheduled_count: int = 0
    on_duty_count: int = 0
    late_count: int = 0
    bko_replacement_count: int = 0
    patrol_scan_count_today: int = 0
    security_incident_count_today: int = 0
    cleaning_area_assignment_count_today: int = 0
    cleaning_checklist_submission_count_today: int = 0
    cleaning_open_issue_count: int = 0
    cleaning_inspection_count_today: int = 0


class ClientPortalOverviewResponse(BaseModel):
    summary: ClientPortalSummary
    services: list[ClientPortalService] = Field(default_factory=list)
    service_metrics: list[ClientPortalServiceMetrics] = Field(default_factory=list)
    sites: list[ClientPortalSite] = Field(default_factory=list)
    on_duty: list[ClientPortalOnDutyItem] = Field(default_factory=list)
    roster: list[ClientPortalRosterItem] = Field(default_factory=list)
    patrol_logs: list[ClientPortalPatrolLogItem] = Field(default_factory=list)
    billing_reports: list[ClientPortalBillingReport] = Field(default_factory=list)
    access: dict[str, object] = Field(default_factory=dict)
    scope: dict[str, object] | None = None
    organization: dict[str, object] | None = None


class ClientServiceContractInput(BaseModel):
    office_id: UUID
    service_line: ContractServiceLine
    contract_reference: str | None = Field(default=None, max_length=100)
    start_date: date
    end_date: date | None = None
    status: Literal["active", "inactive"] = "active"

    @model_validator(mode="after")
    def validate_dates(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date must not precede start_date")
        return self


class ClientCompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    user_ids: list[UUID] = Field(default_factory=list)
    contracts: list[ClientServiceContractInput] = Field(default_factory=list)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("name must not be blank")
        return normalized


class ClientCompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    status: Literal["active", "inactive"] | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("name must not be blank")
        return normalized

    @model_validator(mode="after")
    def require_update(self):
        if self.name is None and self.status is None:
            raise ValueError("At least one non-null field is required")
        return self


class ClientCompanyConfigurationUpdate(BaseModel):
    user_ids: list[UUID]
    contracts: list[ClientServiceContractInput]


class ClientServiceContractResponse(ClientServiceContractInput):
    id: UUID


class ClientCompanyResponse(BaseModel):
    id: UUID
    name: str
    code: str
    status: str
    user_ids: list[UUID] = Field(default_factory=list)
    contracts: list[ClientServiceContractResponse] = Field(default_factory=list)
