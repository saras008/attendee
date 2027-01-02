"""Durable operational alerts. Delivery never accepts or changes a case."""

from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.device_sessions import eligible_users
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import Employee, EmployeeOffice, Office, Organization, Role, User, UserRole
from app.models.operations_notify import OperationsChannel as Channel
from app.models.operations_notify import OperationsDelivery as Delivery
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit

router = APIRouter(prefix="/admin/dashboard/notifications", tags=["Dashboard"])
Context = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]
EXTERNAL = ("whatsapp", "email")


def candidates(org, site, *, digest=False, service=None):
    service_grant = (
        True
        if not service
        else or_(
            (Role.name == "hr_admin") & UserRole.office_id.is_(None),
            select(Employee.id)
            .where(
                Employee.organization_id == org,
                Employee.user_id == User.id,
                Employee.deleted_at.is_(None),
                Employee.status == "active",
                Employee.employment_status != "terminated",
                Employee.service_line == service,
            )
            .correlate(User)
            .exists(),
        )
    )
    local_roles = ("office_admin",) if digest else ("office_admin", "supervisor", "korlap")
    supervisor = (
        select(Employee.id)
        .join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id)
        .where(
            Employee.user_id == User.id,
            Employee.organization_id == org,
            EmployeeOffice.organization_id == org,
            EmployeeOffice.office_id == site,
        )
        .correlate(User)
        .exists()
    )
    restricted = (
        select(Role.id)
        .join(UserRole, UserRole.role_id == Role.id)
        .where(
            UserRole.organization_id == org,
            UserRole.user_id == User.id,
            Role.name.in_(("client_viewer", "auditor")),
        )
        .correlate(User)
        .exists()
    )
    return (
        eligible_users()
        .select_from(User)
        .join(UserRole, UserRole.user_id == User.id)
        .join(Role, Role.id == UserRole.role_id)
        .join(Office, (Office.id == site) & (Office.organization_id == User.organization_id))
        .join(Organization, Organization.id == User.organization_id)
        .where(
            Office.status == "active",
            Office.deleted_at.is_(None),
            Organization.status == "active",
            Organization.deleted_at.is_(None),
            User.organization_id == org,
            UserRole.organization_id == org,
            ~restricted,
            service_grant,
            or_(
                (Role.name == "hr_admin") & UserRole.office_id.is_(None),
                (UserRole.office_id == site) & Role.name.in_(local_roles),
                (Role.name == "supervisor") & UserRole.office_id.is_(None) & supervisor
                if not digest
                else False,
            ),
        )
        .distinct()
    )


async def enqueue_operational_notice(
    db,
    organization_id,
    office_id,
    kind,
    resource_id,
    recipient_user_id,
    *,
    occurrence="initial",
    urgent=False,
    deputy_version=None,
    service=None,
):
    """Insert in the producer transaction, without committing or calling a transport."""
    if kind not in ("digest", "case"):
        raise ValueError("Unsupported notice kind")
    external = "email" if kind == "digest" else "whatsapp" if urgent else None
    rule = await db.get(Channel, (office_id, external)) if external else None
    allowed = set()
    if rule and rule.enabled and rule.organization_id == organization_id:
        allowed = {UUID(key) for key in rule.recipients}
    recipients = (
        {recipient_user_id} if recipient_user_id else allowed if kind == "digest" else set()
    )
    if not recipients:
        return
    active = await db.scalars(
        candidates(organization_id, office_id, digest=kind == "digest", service=service)
        .with_only_columns(User.id)
        .where(User.id.in_(recipients))
    )
    rows = []
    for uid in active:
        channels = ["dashboard"]
        if kind == "case":
            channels.append("push")
        if uid in allowed and deputy_version is None:
            channels.append(external)
        for channel in channels:
            rows.append(
                {
                    "organization_id": organization_id,
                    "office_id": office_id,
                    "resource_id": resource_id,
                    "recipient": uid,
                    "kind": kind,
                    "occurrence": str(occurrence),
                    "urgent": urgent,
                    "channel": channel,
                    "state": "sent" if channel == "dashboard" else "queued",
                    "rule_version": rule.version if channel in EXTERNAL else deputy_version,
                }
            )
    if rows:
        await db.execute(insert(Delivery).values(rows).on_conflict_do_nothing())


async def site_access(db, ctx, office_id, organization_id=None):
    office = await db.scalar(
        select(Office)
        .join(Organization, Organization.id == Office.organization_id)
        .where(
            Office.id == office_id,
            Organization.status == "active",
            Organization.deleted_at.is_(None),
        )
    )
    if (
        not office
        or office.status != "active"
        or office.deleted_at
        or (organization_id and office.organization_id != organization_id)
        or not ctx.can_read_dashboard
        or not ctx.can_read_report_office(office.organization_id, office_id)
    ):
        raise ForbiddenError("Lokasi di luar akses Anda.")
    return office


def can_configure(ctx, org):
    return (
        org == ctx.user.organization_id
        and any(
            g.name == "hr_admin" and g.organization_id == org and g.office_id is None
            for g in ctx.grants
        )
        and not ctx.roles.intersection({"auditor", "client_viewer", "super_admin"})
    )


async def lock_rule(db, office_id, channel, *, write=False):
    # Serialize changes through dispatch without granting channel UPDATE to the worker.
    lock = func.pg_advisory_xact_lock if write else func.pg_advisory_xact_lock_shared
    await db.scalar(select(lock(func.hashtext(f"operations:{office_id}:{channel}"))))


def rule_data(rule):
    return {"enabled": rule.enabled, "version": rule.version, "recipients": rule.recipients}


@router.get("/channels")
async def channels(office_id: UUID, ctx: Context, db: Database):
    site = await site_access(db, ctx, office_id)
    org = site.organization_id
    if not can_configure(ctx, org):
        raise ForbiddenError("Pengaturan hanya untuk HR organisasi.")
    rules = await db.scalars(
        select(Channel).where(Channel.organization_id == org, Channel.office_id == office_id)
    )
    options = await db.execute(
        candidates(org, office_id)
        .with_only_columns(User.id, User.full_name)
        .order_by(User.full_name, User.id)
    )
    digest_ids = set(
        await db.scalars(candidates(org, office_id, digest=True).with_only_columns(User.id))
    )
    return {
        "rules": {r.channel: rule_data(r) for r in rules},
        "people": [{"id": uid, "name": name, "digest": uid in digest_ids} for uid, name in options],
    }


class ChannelUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    recipients: list[UUID] = Field(max_length=50)
    enabled: bool = Field(strict=True)


@router.put("/channels/{channel}")
async def update_channel(
    channel: Literal["email", "whatsapp", "deputy"],
    office_id: UUID,
    value: ChannelUpdate,
    ctx: Context,
    db: Database,
):
    site = await site_access(db, ctx, office_id)
    org = site.organization_id
    if not can_configure(ctx, org):
        raise ForbiddenError("Pengaturan hanya untuk HR organisasi.")
    if value.enabled and not value.recipients:
        raise ValidationError("Pilih penerima yang berwenang.")
    selected = set(value.recipients) if value.enabled else set()
    if channel == "deputy" and len(selected) > 1:
        raise ValidationError("Pilih satu pejabat pengganti.")
    if selected:
        valid = set(
            await db.scalars(
                candidates(org, office_id, digest=channel == "email")
                .with_only_columns(User.id)
                .where(User.id.in_(selected))
            )
        )
        if selected != valid:
            raise ValidationError("Penerima di luar akses lokasi.")
    await lock_rule(db, office_id, channel, write=True)
    row = await db.get(Channel, (office_id, channel), with_for_update=True)
    if (row.version if row else 0) != value.version:
        raise ConflictError("Pengaturan sudah berubah. Muat ulang.")
    before = rule_data(row) if row else None
    if not row:
        row = Channel(organization_id=org, office_id=office_id, channel=channel)
        db.add(row)
    row.enabled = value.enabled
    row.version = value.version + 1
    row.recipients = sorted(map(str, selected))
    await log_audit(
        db,
        ctx,
        action="operations.channel",
        resource_type="office",
        resource_id=office_id,
        before=before,
        after={"channel": channel, **rule_data(row)},
    )
    await db.commit()
    return rule_data(row)


@router.get("")
async def inbox(
    office_id: UUID,
    ctx: Context,
    db: Database,
    organization_id: UUID | None = None,
    page: int = Query(1, ge=1, le=10000),
    failed: bool = False,
):
    site = await site_access(db, ctx, office_id, organization_id)
    org = site.organization_id
    manager = can_configure(ctx, org)
    stmt = select(Delivery).where(Delivery.organization_id == org, Delivery.office_id == office_id)
    if not manager:
        from app.models.entities import OperationCase
        from app.models.shift_digest import ShiftDigest
        from app.phase6.service_access import actor_line

        service = await actor_line(db, ctx)
        if service:
            stmt = stmt.where(
                or_(
                    (Delivery.kind == "case")
                    & Delivery.resource_id.in_(
                        select(OperationCase.id).where(
                            OperationCase.office_id == office_id,
                            OperationCase.service_line == service,
                        )
                    ),
                    (Delivery.kind == "digest")
                    & Delivery.resource_id.in_(
                        select(ShiftDigest.id).where(
                            ShiftDigest.office_id == office_id, ShiftDigest.service_line == service
                        )
                    ),
                )
            )
        stmt = stmt.where(
            Delivery.recipient == ctx.user.id,
            Delivery.recipient.in_(candidates(org, office_id).with_only_columns(User.id)),
            or_(
                Delivery.kind != "digest",
                Delivery.recipient.in_(
                    candidates(org, office_id, digest=True).with_only_columns(User.id)
                ),
            ),
        )
    if failed:
        stmt = stmt.where(Delivery.state.in_(("failed", "blocked")))
    rows = (
        await db.scalars(
            stmt.order_by(Delivery.created_at.desc(), Delivery.urgent.desc(), Delivery.id)
            .offset((page - 1) * 10)
            .limit(11)
        )
    ).all()
    return {
        "can_configure": manager,
        "more": len(rows) > 10,
        "items": [
            {
                "id": d.id,
                "kind": d.kind,
                "reference": d.resource_id.hex[:8].upper(),
                "urgent": d.urgent,
                "channel": d.channel,
                "state": d.state,
                "attempts": d.attempts,
                "created_at": d.created_at,
                "reason": d.reason,
                "retry": manager and d.state == "failed" and d.attempts < 6,
            }
            for d in rows[:10]
        ],
    }


@router.post("/{key}/retry")
async def retry(key: UUID, office_id: UUID, ctx: Context, db: Database):
    site = await site_access(db, ctx, office_id)
    if not can_configure(ctx, site.organization_id):
        raise ForbiddenError("Hanya HR yang dapat mengulang.")
    row = await db.scalar(
        select(Delivery)
        .where(
            Delivery.organization_id == site.organization_id,
            Delivery.office_id == office_id,
            Delivery.id == key,
        )
        .with_for_update()
    )
    if not row or row.state != "failed" or row.attempts >= 6:
        raise ConflictError("Pengiriman tidak dapat diulang.")
    row.state = "queued"
    row.due = datetime.now(UTC)
    row.reason = None
    await log_audit(
        db,
        ctx,
        action="operations.retry",
        resource_type="operations_delivery",
        resource_id=key,
        after={"attempts": row.attempts, "channel": row.channel},
    )
    await db.commit()
    return {"state": "queued"}
