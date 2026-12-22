import re
from datetime import datetime
from uuid import UUID
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.common import ORMModel

ROLE_NAMES = {
    "super_admin", "hr_admin", "office_admin", "supervisor", "employee", "auditor",
    "squad_leader", "bujp_admin", "client_viewer", "korlap",
}


def validate_strong_password(value: str) -> str:
    if len(value) < 12:
        raise ValueError("password must be at least 12 characters")
    if not re.search(r"[a-z]", value):
        raise ValueError("password must contain a lowercase letter")
    if not re.search(r"[A-Z]", value):
        raise ValueError("password must contain an uppercase letter")
    if not re.search(r"\d", value):
        raise ValueError("password must contain a digit")
    if not re.search(r"[^A-Za-z0-9]", value):
        raise ValueError("password must contain a special character")
    return value


class RoleGrant(BaseModel):
    name: str
    organization_id: UUID | None = None
    office_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def known_role(cls, value: str) -> str:
        if value not in ROLE_NAMES:
            raise ValueError(f"unknown role: {value}")
        return value


class AccountCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    full_name: str | None = Field(default=None, max_length=150)
    roles: list[RoleGrant] = Field(default_factory=list)

    @field_validator("password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        return validate_strong_password(value)


class AccountStatusUpdate(BaseModel):
    is_active: bool


class BulkAccountItem(BaseModel):
    employee_id: UUID
    email: str | None = Field(default=None, max_length=255)
    role: Literal["employee", "supervisor", "squad_leader", "korlap"] = "employee"
    office_id: UUID | None = None


class BulkAccountRequest(BaseModel):
    organization_id: UUID
    employees: list[BulkAccountItem] = Field(min_length=1, max_length=25)
    dry_run: bool = True


class BulkAccountResultItem(BaseModel):
    employee_id: UUID
    email: str | None = None
    status: Literal["ready", "created", "skipped", "failed"]
    reason: str | None = None
    initial_password: str | None = None


class AccountEmailUpdate(BaseModel):
    email: EmailStr = Field(max_length=255)


class PasswordReset(BaseModel):
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, value: str) -> str:
        return validate_strong_password(value)


class RoleGrantResponse(ORMModel):
    id: UUID
    name: str
    organization_id: UUID | None
    office_id: UUID | None


class AccountResponse(ORMModel):
    user_id: UUID
    employee_id: UUID
    email: str
    full_name: str
    is_active: bool
    token_version: int
    created_at: datetime
    roles: list[RoleGrantResponse]
