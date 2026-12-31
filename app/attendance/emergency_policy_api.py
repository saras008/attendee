"""HR-only temporary extensions to clock-in and clock-out windows."""

from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.approval_service import local_context
from app.attendance.services.policy_notices import admins
from app.attendance.services.policy_versions import lock_organization, validate_scope
from app.biometrics.services._common import utcnow
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import AttendanceEmergencyPolicy as Rule
from app.models.entities import Employee, EmployeeOffice, PolicyNotice, RosterAssignment
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.repositories.tenant import require_active_organization
from app.services.audit_service import log_audit

router = APIRouter(prefix="/admin/attendance-emergency-policies", tags=["Attendance Policies"])


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    office_id: UUID
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    extra_minutes: int = Field(strict=True, ge=1, le=120)
    reason: str = Field(min_length=10, max_length=500)
    evidence: str = Field(min_length=10, max_length=500)


class Decision(BaseModel, extra="forbid"):
    decision: Literal["approve", "reject"]


Database = Annotated[AsyncSession, Depends(get_db)]


async def manager(ctx: Annotated[TenantContext, Depends(get_tenant_context)], db: Database):
    ctx = local_context(ctx)
    ctx.assert_read_only()
    ctx.assert_org_manage(ctx.organization_id)
    await require_active_organization(db, ctx.organization_id)
    return ctx


Manager = Annotated[TenantContext, Depends(manager)]


def response(row, ctx):
    return {
        **Proposal.model_validate(row, from_attributes=True).model_dump(),
        "id": row.id,
        "status": row.status,
        "submitted_by_me": row.submitted_by == ctx.user.id,
    }


async def save(db, ctx, row, request, office):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="attendance_policy.emergency." + row.status,
        resource_type="attendance_emergency_policy",
        resource_id=row.id,
        request=request,
        after={
            "office_id": str(row.office_id),
            "extra_minutes": row.extra_minutes,
            "starts_at": row.starts_at.isoformat(),
            "ends_at": row.ends_at.isoformat(),
        },
    )
    org = row.organization_id
    recipients = set(await db.scalars(admins(org))) | {row.submitted_by}
    if row.status == "approved":
        members = select(EmployeeOffice.employee_id).where(
            EmployeeOffice.organization_id == org, EmployeeOffice.office_id == row.office_id
        )
        assigned = select(RosterAssignment.employee_id).where(
            RosterAssignment.organization_id == org,
            RosterAssignment.office_id == row.office_id,
            RosterAssignment.planned_start < row.ends_at,
            RosterAssignment.planned_end >= row.starts_at - timedelta(days=1),
        )
        people = members.union(assigned)
        managers = select(Employee.manager_id).where(
            Employee.organization_id == org, Employee.id.in_(people)
        )
        recipients.update(
            await db.scalars(
                select(Employee.user_id).where(
                    Employee.organization_id == org,
                    Employee.deleted_at.is_(None),
                    Employee.status == "active",
                    Employee.id.in_(people) | Employee.id.in_(managers),
                )
            )
        )
    state = {"pending": "menunggu persetujuan", "approved": "disetujui", "rejected": "ditolak"}[
        row.status
    ]
    zone = local_zone(office.timezone)
    message = (
        f"Perpanjangan batas masuk dan pulang {row.extra_minutes} menit di {office.name} {state}. "
        f"{row.starts_at.astimezone(zone):%d/%m/%Y %H:%M} – {row.ends_at.astimezone(zone):%d/%m/%Y %H:%M %Z}."
    )
    for user_id in recipients - {None}:
        db.add(
            PolicyNotice(
                organization_id=org,
                user_id=user_id,
                event=f"{row.id}:{row.status}",
                message=message,
                email_pending=False,
            )
        )
    result = response(row, ctx)
    await db.commit()
    return result


@router.get("")
async def list_rules(office_id: UUID, ctx: Manager, db: Database):
    await validate_scope(db, ctx.organization_id, office_id, None)
    rows = await db.scalars(
        select(Rule)
        .where(
            Rule.organization_id == ctx.organization_id,
            Rule.office_id == office_id,
        )
        .order_by(Rule.submitted_at.desc())
        .limit(100)
    )
    return [response(row, ctx) for row in rows]


@router.post("", status_code=201)
async def submit(payload: Proposal, request: Request, ctx: Manager, db: Database):
    office = await validate_scope(db, ctx.organization_id, payload.office_id, None)
    now = utcnow()
    if (
        office.status != "active"
        or payload.ends_at <= now
        or not timedelta() < payload.ends_at - payload.starts_at <= timedelta(hours=24)
    ):
        raise ValidationError(
            "Pilih lokasi aktif dan rentang darurat maksimal 24 jam yang belum berakhir."
        )
    row = Rule(
        **payload.model_dump(),
        organization_id=ctx.organization_id,
        status="pending",
        submitted_at=now,
        submitted_by=ctx.user.id,
    )
    db.add(row)
    return await save(db, ctx, row, request, office)


@router.post("/{rule_id}/decision")
async def decide(rule_id: UUID, payload: Decision, request: Request, ctx: Manager, db: Database):
    org = ctx.organization_id
    await lock_organization(db, org)
    row = await db.scalar(
        select(Rule).where(Rule.organization_id == org, Rule.id == rule_id).with_for_update()
    )
    if not row:
        raise NotFoundError("Kebijakan darurat tidak ditemukan.")
    if row.submitted_by == ctx.user.id:
        raise ForbiddenError("Keputusan memerlukan administrator lain.")
    if row.status != "pending":
        raise ConflictError("Pengajuan sudah diputuskan.")
    office = await validate_scope(db, org, row.office_id, None)
    now = utcnow()
    if payload.decision == "approve":
        if office.status != "active" or row.ends_at <= now:
            raise ConflictError("Lokasi tidak aktif atau periode sudah berakhir.")
        if await db.scalar(
            select(Rule.id).where(
                Rule.organization_id == org,
                Rule.office_id == row.office_id,
                Rule.status == "approved",
                Rule.starts_at < row.ends_at,
                Rule.ends_at > row.starts_at,
            )
        ):
            raise ConflictError("Sudah ada kebijakan darurat pada rentang ini.")
    row.status = "approved" if payload.decision == "approve" else "rejected"
    row.decided_by, row.decided_at = ctx.user.id, now
    return await save(db, ctx, row, request, office)
