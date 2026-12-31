from typing import Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

ServiceLine = Literal["security", "cleaning", "manpower", "driver"]

T = TypeVar("T")


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    page_size: int
    pages: int


class MessageResponse(BaseModel):
    message: str


class StatusUpdate(BaseModel):
    status: str = Field(pattern="^(active|inactive)$")
