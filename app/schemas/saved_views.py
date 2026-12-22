from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class SavedViewCreate(BaseModel):
    page_key: str = Field(min_length=1, max_length=100)
    name: str = Field(min_length=1, max_length=120)
    filters: dict = Field(default_factory=dict)
    is_shared: bool = False


class SavedViewResponse(ORMModel):
    id: UUID
    user_id: UUID
    organization_id: UUID
    page_key: str
    name: str
    filters: dict
    is_shared: bool
    created_at: datetime
    updated_at: datetime
    can_delete: bool = False
