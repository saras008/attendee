"""Requests for HR review of operational photos. No client-provided storage paths."""
from uuid import UUID
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.api.v1.endpoints.photo_policy import can_manage
from app.biometrics.services._common import require_self_employee
from app.core.database import get_db
from app.models.entities import AuditLog, Employee
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.privacy_holds import held, lock_holds
from app.services.audit_service import log_audit

router = APIRouter(prefix="/photo-privacy", tags=["Operational photos"])


class Report(BaseModel, extra="forbid"):
    proof_id: str = Field(pattern=r"^[a-zA-Z0-9-]{8,100}$")
    kind: Literal["Absensi", "Patroli", "Kebersihan", "Driver"]
    event: Literal["view", "share", "save", "deletion_requested"]


class Resolution(BaseModel, extra="forbid", str_strip_whitespace=True):
    decision: Literal["completed", "denied"]
    reason: str = Field(min_length=5, max_length=300)


@router.post("")
async def report(body: Report, ctx: TenantContext = Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    employee = await require_self_employee(db, ctx)
    if employee.organization_id != ctx.organization_id or employee.user_id != ctx.user.id:
        raise HTTPException(403)
    await log_audit(db, ctx, action="photo.local." + body.event, resource_type="employee",
                    resource_id=employee.id, after=body.model_dump())
    await db.commit()
    return {"accepted": True}


def requests(ctx):
    if not can_manage(ctx):
        raise HTTPException(403)
    resolved = aliased(AuditLog)
    return select(AuditLog, Employee.full_name).join(Employee, Employee.id == AuditLog.resource_id).where(
        AuditLog.action == "photo.local.deletion_requested", AuditLog.organization_id == ctx.organization_id,
        Employee.organization_id == ctx.organization_id, AuditLog.actor_id != ctx.user.id,
        ~select(resolved.id).where(resolved.resource_id == AuditLog.id, resolved.resource_type == "photo_request",
                                  resolved.organization_id == ctx.organization_id).exists())


@router.get("")
async def pending(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    rows = await db.execute(requests(ctx).add_columns(held(ctx.organization_id, Employee.id)).order_by(AuditLog.created_at).limit(100))
    return [dict(id=item.id, name=name, review=review, **item.after_data) for item, name, review in rows]


@router.post("/{request_id}")
async def resolve(request_id: UUID, body: Resolution, ctx: TenantContext = Depends(get_tenant_context),
                  db: AsyncSession = Depends(get_db)):
    await lock_holds(db)
    row = await db.scalar(requests(ctx).where(AuditLog.id == request_id).with_for_update(of=AuditLog))
    if not row or not await db.scalar(requests(ctx).where(AuditLog.id == request_id)):
        raise HTTPException(404)
    if body.decision == "completed" and await db.scalar(select(held(ctx.organization_id, row.resource_id))):
        raise HTTPException(409, "Dalam peninjauan")
    await log_audit(db, ctx, action="photo.deletion." + body.decision,
                    resource_type="photo_request", resource_id=row.id, after=body.model_dump())
    await db.commit()
    return {"recorded": True}
