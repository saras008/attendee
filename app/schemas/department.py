from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel, StatusUpdate


class DepartmentBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    description: str | None = Field(default=None, max_length=2000)


class DepartmentCreate(DepartmentBase):
    pass


class DepartmentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")


class DepartmentStatusUpdate(StatusUpdate):
    pass


class DepartmentResponse(ORMModel):
    id: UUID
    organization_id: UUID
    name: str
    code: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class DepartmentServiceLineSummary(BaseModel):
    service_line: Literal["security", "cleaning", "manpower"]
    active_contracts: int


class DepartmentOrganizationSummary(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_code: str
    organization_status: str
    service_type: Literal["security", "cleaning", "manpower"] | None
    departments_total: int
    departments_active: int
    departments_inactive: int
    employees_without_department: int
    contracted_services: list[DepartmentServiceLineSummary] = Field(default_factory=list)


class DepartmentEmployeeCount(BaseModel):
    department_id: UUID
    organization_id: UUID
    employee_count: int


class DepartmentOverviewResponse(BaseModel):
    organizations_total: int
    organizations_active: int
    organizations_with_departments: int
    departments_total: int
    departments_active: int
    departments_in_inactive_organizations: int
    employees_without_department: int
    organizations: list[DepartmentOrganizationSummary]
    department_employee_counts: list[DepartmentEmployeeCount]
