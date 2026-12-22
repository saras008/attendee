from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class AnnouncementCreate(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    body: str = Field(min_length=1, max_length=4000)
    office_id: UUID | None = None
    requires_acknowledgement: bool = False
    expires_at: datetime | None = None
    notify_scope: Literal["none", "site", "organization"] | None = Field(default=None)


class AnnouncementAdminResponse(ORMModel):
    id: UUID
    office_id: UUID | None
    title: str
    body: str
    requires_acknowledgement: bool
    expires_at: datetime | None
    created_at: datetime
    recipient_count: int
    read_count: int
    acknowledged_count: int


class EmployeeAnnouncementResponse(ORMModel):
    id: UUID
    title: str
    body: str
    requires_acknowledgement: bool
    expires_at: datetime | None
    created_at: datetime
    read_at: datetime | None
    acknowledged_at: datetime | None


class AnnouncementReceiptResponse(ORMModel):
    announcement_id: UUID
    employee_id: UUID
    read_at: datetime | None
    acknowledged_at: datetime | None
