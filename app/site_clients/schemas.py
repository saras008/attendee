from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import ServiceLine
from app.core.timezones import DEFAULT_TIMEZONE

ContractStatus = Literal["aktif", "perpanjangan", "tanpa_kontrak"]

NON_NULLABLE_UPDATE_FIELDS = ("site_name", "latitude", "longitude", "geofence_radius")


class SiteClientCreate(BaseModel):
    site_name: str = Field(min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    client_name: str | None = Field(default=None, max_length=150)
    region: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=2000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    geofence_radius: int = Field(default=100, ge=25, le=500)
    geofence_override_enabled: bool = False
    timezone: str = Field(default=DEFAULT_TIMEZONE, max_length=60)
    weekly_scheduled_minutes_limit: int = Field(default=0, ge=0, le=10080)
    status: str = Field(default="active", pattern="^(active|inactive)$")
    pic_employee_id: UUID | None = None
    service_line: ServiceLine | None = None
    service_lines: list[ServiceLine] = Field(default_factory=list)
    contract_reference: str | None = Field(default=None, max_length=100)
    contract_start_date: date | None = None
    contract_end_date: date | None = None

    @field_validator("site_name")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be blank")
        return cleaned

    @field_validator("code", mode="before")
    @classmethod
    def uppercase_code(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @field_validator("client_name")
    @classmethod
    def strip_optional_client(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @model_validator(mode="after")
    def end_not_before_start(self) -> "SiteClientCreate":
        if (
            self.contract_end_date is not None
            and self.contract_start_date is not None
            and self.contract_end_date < self.contract_start_date
        ):
            raise ValueError("contract_end_date must not precede contract_start_date")
        return self


class SiteClientUpdate(BaseModel):
    expected_version: str | None = None
    site_name: str | None = Field(default=None, min_length=1, max_length=150)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    region: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geofence_radius: int | None = Field(default=None, ge=25, le=500)
    geofence_override_enabled: bool | None = None
    timezone: str | None = Field(default=None, max_length=60)
    weekly_scheduled_minutes_limit: int | None = Field(default=None, ge=0, le=10080)
    status: str | None = Field(default=None, pattern="^(active|inactive)$")
    pic_employee_id: UUID | None = None
    client_name: str | None = None
    service_line: ServiceLine | None = None
    service_lines: list[ServiceLine] | None = None
    contract_reference: str | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None = None
    contract_active: bool | None = None

    @field_validator("code", mode="before")
    @classmethod
    def uppercase_code(cls, value: object) -> object:
        return value.upper() if isinstance(value, str) else value

    @model_validator(mode="after")
    def reject_null_required_fields(self) -> "SiteClientUpdate":
        for field_name in NON_NULLABLE_UPDATE_FIELDS:
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        start = self.contract_start_date
        end = self.contract_end_date
        if start is not None and end is not None and end < start:
            raise ValueError("contract_end_date must not precede contract_start_date")
        return self


class SiteClientRow(BaseModel):
    version: str
    id: UUID
    code: str
    site_name: str
    region: str | None
    address: str | None
    latitude: float
    longitude: float
    geofence_radius: int
    geofence_override_enabled: bool
    timezone: str
    weekly_scheduled_minutes_limit: int
    status: str
    client_company_id: UUID | None
    client_name: str | None
    client_count: int
    service_line: str | None
    service_lines: list[str] = Field(default_factory=list)
    contract_status: ContractStatus
    contract_reference: str | None = None
    contract_start_date: date | None = None
    contract_end_date: date | None
    contract_active: bool = False
    pic_employee_id: UUID | None
    pic_name: str | None
    personnel_count: int
    present_today: int
    attendance_rate: int


class SiteClientKpis(BaseModel):
    active_client_count: int
    site_count: int
    personnel_count: int
    attendance_rate: int
    expiring_contract_count: int


class SiteClientListResponse(BaseModel):
    kpis: SiteClientKpis
    regions: list[str]
    items: list[SiteClientRow]
    total: int
    page: int
    page_size: int
    pages: int
