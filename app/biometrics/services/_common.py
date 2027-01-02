import hashlib
import hmac
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationError
from app.models.entities import Employee
from app.permissions.context import TenantContext
from app.repositories.tenant import employee_office_ids


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def secrets_match(left: str, right: str) -> bool:
    return hmac.compare_digest(left, right)


async def require_manageable_employee(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID
) -> Employee:
    employee = await db.get(Employee, employee_id)
    if employee is None or employee.deleted_at is not None:
        raise NotFoundError("Employee not found")
    ctx.assert_org_access(employee.organization_id)
    offices = await employee_office_ids(db, employee_id)
    if not ctx.can_manage_employee(employee.organization_id, offices):
        raise ForbiddenError("Employee biometric management permission required")
    if employee.status != "active" or employee.employment_status != "active":
        raise ValidationError("Employee is not active")
    return employee


async def require_self_employee(
    db: AsyncSession, ctx: TenantContext, *, for_update: bool = False
) -> Employee:
    if ctx.employee_id is None:
        raise ForbiddenError("An authenticated employee account is required")
    if for_update:
        # Revalidate the latest employment state after acquiring the row lock.
        employee = await db.get(Employee, ctx.employee_id, with_for_update=True, populate_existing=True)
    else:
        employee = await db.get(Employee, ctx.employee_id)
    if employee is None or employee.deleted_at is not None:
        raise NotFoundError("Employee not found")
    ctx.assert_org_access(employee.organization_id)
    if employee.status != "active" or employee.employment_status != "active":
        raise ValidationError("Employee is not active")
    return employee


async def consume_challenge(
    db: AsyncSession,
    model,
    session_id: UUID,
    *,
    nonce: str,
    challenge_type: str,
) -> datetime:
    now = utcnow()
    result = await db.execute(
        sql_update(model)
        .where(
            model.id == session_id,
            model.challenge_hash == hash_secret(nonce),
            model.challenge_type == challenge_type,
            model.challenge_expires_at > now,
            model.challenge_consumed_at.is_(None),
        )
        .values(challenge_consumed_at=now)
    )
    if result.rowcount != 1:
        raise ValidationError("Challenge is expired, invalid, or already used")
    return now
