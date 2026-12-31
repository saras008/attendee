from pydantic import BaseModel, EmailStr, Field
from uuid import UUID

from app.schemas.common import ORMModel


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    # Additive device-binding fields; ignored unless DEVICE_BINDING_REQUIRED is enabled.
    device_id: str | None = Field(default=None, min_length=8, max_length=255)
    device_platform: str | None = Field(default=None, max_length=50)
    device_label: str | None = Field(default=None, max_length=255)


class RefreshRequest(BaseModel):
    refresh_token: str
    # Additive device-binding fields; ignored unless enforcement is enabled.
    device_id: str | None = Field(default=None, min_length=8, max_length=255)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    device_bound: bool = False
    device_reset_required: bool = False


class UserResponse(ORMModel):
    web_session: bool = False
    monitor_only: bool = False
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
