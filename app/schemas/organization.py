from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.core.timezones import DEFAULT_TIMEZONE
from app.schemas.common import ORMModel

ServiceType = Literal["security", "cleaning", "manpower"]


class OrganizationBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    description: str | None = Field(default=None, max_length=2000)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=2000)
    timezone: str = Field(default=DEFAULT_TIMEZONE, max_length=60)
    service_type: ServiceType | None = None


class OrganizationCreate(OrganizationBase):
    pass


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = Field(default=None, max_length=2000)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=2000)
    timezone: str | None = Field(default=None, max_length=60)
    service_type: ServiceType | None = None


class OrganizationConfigUpdate(BaseModel):
    timezone: str | None = Field(default=None, max_length=60)
    service_type: ServiceType | None = None
    selfie_retention_days: int | None = Field(default=None, ge=0, le=3650)
    selfie_retention_configured: bool | None = None


class OrganizationResponse(ORMModel):
    id: UUID
    name: str
    code: str
    description: str | None
    email: str | None
    phone: str | None
    address: str | None
    timezone: str
    status: str
    service_type: ServiceType | None
    selfie_retention_days: int | None
    selfie_retention_configured: bool
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
