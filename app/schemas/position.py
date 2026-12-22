from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel, StatusUpdate


class PositionBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    description: str | None = Field(default=None, max_length=2000)


class PositionCreate(PositionBase):
    pass


class PositionUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")


class PositionStatusUpdate(StatusUpdate):
    pass


class PositionResponse(ORMModel):
    id: UUID
    organization_id: UUID
    name: str
    code: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None


class PositionServiceLineSummary(BaseModel):
    service_line: Literal["security", "cleaning", "manpower"]
    active_contracts: int
    active_clients: int


class PositionOrganizationSummary(BaseModel):
    organization_id: UUID
    organization_name: str
    organization_code: str
    organization_status: str
    service_type: Literal["security", "cleaning", "manpower"] | None
    positions_total: int
    positions_active: int
    employees_without_position: int
    contracted_services: list[PositionServiceLineSummary] = Field(default_factory=list)


class PositionEmployeeCount(BaseModel):
    position_id: UUID
    organization_id: UUID
    employee_count: int


class PositionOverviewResponse(BaseModel):
    organizations_total: int
    organizations_active: int
    positions_total: int
    positions_active: int
    employees_without_position: int
    organizations: list[PositionOrganizationSummary]
    position_employee_counts: list[PositionEmployeeCount]
