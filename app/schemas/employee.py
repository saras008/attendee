from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ServiceLine, ORMModel, StatusUpdate


class EmployeeBase(BaseModel):
    employee_number: str = Field(min_length=1, max_length=50, pattern="^[A-Za-z0-9_-]+$")
    full_name: str = Field(min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    gender: str | None = Field(default=None, pattern="^(male|female|other)$")
    date_of_birth: date | None = None
    hire_date: date | None = None
    employment_type: str = Field(default="full_time", pattern="^(full_time|part_time|contract|intern)$")
    employment_status: str = Field(
        default="active", pattern="^(active|onboarding|on_leave|terminated|draft|suspended|exiting|archived)$"
    )
    service_line: ServiceLine | None = None
    department_id: UUID | None = None
    position_id: UUID | None = None
    manager_id: UUID | None = None


class EmployeeCreate(EmployeeBase):
    identity_reviewed: bool = Field(default=False, strict=True)
    office_ids: list[UUID] = Field(default_factory=list)
    primary_office_id: UUID | None = None


class EmployeeUpdate(BaseModel):
    employee_number: str | None = None
    identity_reviewed: bool = Field(default=False, strict=True)
    expected_updated_at: datetime | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    gender: str | None = Field(default=None, pattern="^(male|female|other)$")
    date_of_birth: date | None = None
    hire_date: date | None = None
    employment_type: str | None = Field(
        default=None, pattern="^(full_time|part_time|contract|intern)$"
    )
    employment_status: str | None = Field(
        default=None, pattern="^(active|onboarding|on_leave|terminated|draft|suspended|exiting|archived)$"
    )
    service_line: str | None = Field(
        default=None, pattern="^(security|cleaning|manpower)$"
    )
    department_id: UUID | None = None
    position_id: UUID | None = None
    manager_id: UUID | None = None


class EmployeeStatusUpdate(StatusUpdate):
    employment_status: str | None = Field(default=None, pattern="^(active|onboarding|on_leave|terminated|draft|suspended|exiting|archived)$")


class EmployeeOfficeAssign(BaseModel):
    office_id: UUID
    is_primary: bool = False


class EmployeeOfficeResponse(ORMModel):
    office_id: UUID
    office_name: str
    office_code: str
    is_primary: bool


class EmployeeResponse(ORMModel):
    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    organization_code: str | None = None
    organization_service_type: str | None = None
    primary_office_name: str | None = None
    employee_number: str
    full_name: str
    email: str | None
    phone: str | None
    gender: str | None
    date_of_birth: date | None
    hire_date: date | None
    employment_type: str
    employment_status: str
    status: str
    service_line: str
    department_id: UUID | None
    position_id: UUID | None
    manager_id: UUID | None
    user_id: UUID | None
    created_at: datetime
    updated_at: datetime
    department_name: str | None = None
    position_name: str | None = None
    deleted_at: datetime | None


class EmploymentEntry(ORMModel):
    period: int
    employment_status: str
    hire_date: date | None
    effective_at: datetime
    source: str


class EmployeeDetailResponse(EmployeeResponse):
    employment_history: list[EmploymentEntry] = Field(default_factory=list)
    readiness: str | None = None
    account_status: str | None = None
    offices: list[EmployeeOfficeResponse] = Field(default_factory=list)
    department_name: str | None = None
    position_name: str | None = None


class EmployeeOrganizationSummary(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_code: str
    organization_status: str
    service_type: str | None
    total_employees: int
    active_employees: int
    onboarding_employees: int
    on_leave_employees: int
    terminated_employees: int
    employees_without_office: int


class EmployeeOverviewResponse(BaseModel):
    organizations_total: int
    organizations_active: int
    total_employees: int
    active_employees: int
    onboarding_employees: int
    on_leave_employees: int
    terminated_employees: int
    employees_without_office: int
    organizations: list[EmployeeOrganizationSummary]
