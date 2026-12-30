from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class DeviceBindingResponse(ORMModel):
    verified: bool = False
    id: UUID
    user_id: UUID
    device_platform: str | None
    device_label: str | None
    status: str
    bound_at: datetime
    last_seen_at: datetime | None
    revoked_at: datetime | None
    revoke_reason: str | None


class DeviceResetRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)
