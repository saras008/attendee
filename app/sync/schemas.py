from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

PhotoCategory = Literal["attendance", "patrol", "cleaning", "issue"]


class PresignRequest(BaseModel):
    event_uuid: UUID
    category: PhotoCategory
    captured_date: date
    captured_at: datetime | None = None
    attendance_session_id: UUID | None = None
    checkpoint_id: UUID | None = None
    content_type: Literal["image/jpeg"] = "image/jpeg"
    byte_size: int = Field(ge=1, le=2 * 1024 * 1024)
    sha256: str = Field(pattern="^[a-f0-9]{64}$")


class PresignResponse(BaseModel):
    upload_url: str
    method: Literal["PUT"] = "PUT"
    object_key: str
    storage_profile_id: UUID | None = None
    content_type: Literal["image/jpeg"] = "image/jpeg"
    byte_size: int
    expires_in: int
    required_headers: dict[str, str] = Field(
        default_factory=lambda: {"Content-Type": "image/jpeg"}
    )
