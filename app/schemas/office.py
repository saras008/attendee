from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.core.timezones import DEFAULT_TIMEZONE
from app.schemas.common import ORMModel, StatusUpdate


class OfficeBase(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")
    address: str | None = Field(default=None, max_length=2000)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    geofence_radius: int = Field(default=100, ge=1, le=100_000)
    geofence_override_enabled: bool = False
    timezone: str = Field(default=DEFAULT_TIMEZONE, max_length=60)
    weekly_scheduled_minutes_limit: int = Field(default=0, ge=0, le=10080)

    @field_validator("latitude", "longitude")
    @classmethod
    def finite_coordinates(cls, value: float) -> float:
        import math

        if not math.isfinite(value):
            raise ValueError("coordinate must be finite")
        return value


class OfficeCreate(OfficeBase):
    status: str = Field(default="active", pattern="^(active|inactive)$")
    region: str | None = Field(default=None, max_length=50)
    pic_employee_id: UUID | None = None


class OfficeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    region: str | None = Field(default=None, max_length=50)
    pic_employee_id: UUID | None = None
    address: str | None = Field(default=None, max_length=2000)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    geofence_radius: int | None = Field(default=None, ge=1, le=100_000)
    geofence_override_enabled: bool | None = None
    timezone: str | None = Field(default=None, max_length=60)
    weekly_scheduled_minutes_limit: int = Field(default=0, ge=0, le=10080)
    code: str | None = Field(default=None, min_length=1, max_length=50, pattern="^[A-Z0-9_-]+$")


class OfficeStatusUpdate(StatusUpdate):
    pass


class OfficeResponse(ORMModel):
    id: UUID
    organization_id: UUID
    name: str
    code: str
    address: str | None
    region: str | None
    pic_employee_id: UUID | None
    latitude: float
    longitude: float
    geofence_radius: int
    geofence_override_enabled: bool
    timezone: str
    weekly_scheduled_minutes_limit: int
    status: str
    created_at: datetime
    updated_at: datetime
    deleted_at: datetime | None
