"""BKO proposals are inert until the final operational approval."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from pydantic import AwareDatetime, BaseModel, Field, StringConstraints
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.bko_request import BkoRequest
from app.models.entities import (
    BkoAssignment,
    Employee,
    Office,
    PolicyNotice,
    Role,
    RosterAssignment,
    RosterPost,
    Shift,
    User,
    UserRole,
)
from app.permissions.context import (
    BUJP_ADMIN,
    HR_ADMIN,
    KORLAP,
    OFFICE_ADMIN,
    SQUAD_LEADER,
    SUPERVISOR,
    TenantContext,
)
from app.permissions.dependencies import get_tenant_context
from app.roster import candidates, service
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit

router = APIRouter(prefix="/roster/bko", tags=["Roster"])
Context = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
ADMINS = {OFFICE_ADMIN, HR_ADMIN, BUJP_ADMIN}
MANAGERS = ADMINS | {KORLAP}
READERS = MANAGERS | {SQUAD_LEADER, SUPERVISOR}


class Window(BaseModel, extra="forbid"):
    office_id: UUID
    post_id: UUID
    duty_date: date
    planned_start: AwareDatetime
    planned_end: AwareDatetime
    shift_id: UUID | None = None
    replaces_employee_id: UUID | None = None
    assignment_id: UUID | None = None


class Proposal(Window):
    kind: Literal["replacement", "additional"]
    emergency: bool
    replacement_employee_id: UUID
    reason: Reason
    idempotency_key: str = Field(min_length=8, max_length=100)


class Decision(BaseModel, extra="forbid"):
    expected_status: str
    approved: bool
    reason: Reason


def permitted(ctx, org, site, roles):
    return ctx.is_super_admin or any(
        g.name in roles
        and (g.organization_id or ctx.organization_id) == org
        and (
            g.office_id == site
            or (g.office_id is None and (g.name == HR_ADMIN or site in ctx.employee_office_ids))
        )
        for g in ctx.grants
    )


def stages(item):
    steps = ["origin", "destination"] if item.assessment["cross_site"] else ["destination"]
    if item.assessment["overtime_minutes"]:
        steps.append("overtime")
    if item.payload["emergency"]:
        steps.append("emergency")
    return steps


def can_decide(ctx, item):
    if item.status in ("active", "rejected") or ctx.user.id == item.requested_by:
        return False
    if ctx.employee_id and str(ctx.employee_id) in (
        item.payload["replacement_employee_id"],
        item.payload["replaces_employee_id"],
    ):
        return False
    site = item.origin_id if item.status == "origin" else item.office_id
    roles = {HR_ADMIN} if item.status in ("overtime", "review") else MANAGERS
    if item.status == "review" and datetime.now(UTC) < datetime.fromisoformat(
        item.payload["planned_end"]
    ):
        return False
    return permitted(ctx, item.organization_id, site, roles)


async def validate_window(db, ctx, office, post, payload):
    if (
        not post
        or post.office_id != office.id
        or post.organization_id != office.organization_id
        or post.service_line == "driver"
    ):
        raise ValidationError("Pilih pos aktif lokasi tujuan. BKO Driver mengikuti kontrak.")
    if not permitted(ctx, office.organization_id, office.id, READERS):
        raise ForbiddenError("Akses penugasan diperlukan.")
    if payload.planned_end <= datetime.now(UTC):
        raise ConflictError("Waktu penugasan sudah berakhir.")
    if payload.replaces_employee_id:
        if not payload.assignment_id:
            raise ValidationError("Rujuk penugasan asal.")
        duty = await db.scalar(
            select(RosterAssignment)
            .where(
                RosterAssignment.id == payload.assignment_id,
                RosterAssignment.office_id == office.id,
                RosterAssignment.organization_id == office.organization_id,
                RosterAssignment.post_id == post.id,
                RosterAssignment.service_line == post.service_line,
                RosterAssignment.employee_id == payload.replaces_employee_id,
                RosterAssignment.status == "assigned",
                RosterAssignment.source != "relief",
                RosterAssignment.attendance_record_id.is_(None),
                RosterAssignment.duty_date == payload.duty_date,
                RosterAssignment.planned_start == payload.planned_start,
                RosterAssignment.planned_end == payload.planned_end,
                RosterAssignment.shift_id == payload.shift_id,
            )
            .with_for_update()
        )
        if not duty:
            raise ConflictError("Penugasan asal berubah atau sudah dimulai.")
        if not permitted(ctx, office.organization_id, office.id, ADMINS) and not await db.scalar(
            matrix._employee_scope(ctx, office).where(Employee.id == duty.employee_id)
        ):
            raise ForbiddenError("Penugasan di luar tim.")
        if duty.shift_id:
            await service._site_shift(db, office, duty.shift_id, replacement=True)
    else:
        if payload.assignment_id:
            raise ValidationError("Pilih petugas asal untuk penggantian.")
        await service._site_shift(db, office, payload.shift_id)
        shift = await db.get(Shift, payload.shift_id)
        if matrix._window(payload.duty_date, shift, local_zone(office.timezone)) != (
            payload.planned_start,
            payload.planned_end,
        ):
            raise ValidationError("Jam tambahan harus sama dengan template tujuan.")


async def guard_activation(db, ctx, office, post, payload, authorization):
    if authorization is None:
        if not permitted(ctx, office.organization_id, office.id, ADMINS):
            raise ForbiddenError("Ajukan BKO untuk persetujuan lokasi.")
        if not payload.replaces_employee_id:
            await service._site_shift(db, office, payload.shift_id)
            raise ConflictError("BKO tambahan memerlukan pengajuan.")
        if await db.scalar(
            select(BkoRequest.id).where(
                BkoRequest.office_id == office.id,
                BkoRequest.idempotency_key == payload.idempotency_key,
            )
        ):
            raise ConflictError("Referensi sudah digunakan untuk pengajuan.")
    elif (
        authorization.payload != payload.model_dump(mode="json")
        or authorization.status != stages(authorization)[-1]
        or authorization.bko_id
        or not can_decide(ctx, authorization)
    ):
        raise ForbiddenError("Persetujuan tidak sesuai.")
    assessment = jsonable_encoder(await candidates.assess(db, office, post, payload))
    if authorization is None:
        if assessment["cross_site"] or assessment["overtime_minutes"]:
            raise ConflictError("BKO lintas lokasi atau lembur memerlukan pengajuan.")
    elif assessment != authorization.assessment:
        raise ConflictError("Dampak penugasan berubah. Ajukan ulang.")


async def check_proposal(db, ctx, payload):
    office = await service._get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    await validate_window(db, ctx, office, post, payload)
    # Check the requester's scope before disclosing a candidate's availability.
    origin_id = await db.scalar(
        select(matrix._primary_office())
        .select_from(Employee)
        .where(
            Employee.id == payload.replacement_employee_id,
            Employee.organization_id == office.organization_id,
        )
        .with_for_update(of=Employee)
    )
    if not origin_id:
        raise ForbiddenError("Kandidat di luar lingkup penempatan.")
    if not permitted(ctx, office.organization_id, office.id, ADMINS):
        await matrix._office_in_scope(db, ctx, office.id)
        if origin_id != office.id or not await db.scalar(
            matrix._employee_scope(ctx, office).where(
                Employee.id == payload.replacement_employee_id
            )
        ):
            raise ForbiddenError("Kandidat di luar tim.")
    elif not permitted(ctx, office.organization_id, origin_id, ADMINS):
        raise ForbiddenError("Akses lokasi asal diperlukan.")
    assessment = await candidates.assess(db, office, post, payload)
    if assessment["origin_id"] != origin_id:
        raise ConflictError("Penempatan berubah. Muat ulang kandidat.")
    return office, assessment


async def present(db, ctx, item):
    data = item.payload
    site = await db.get(Office, item.office_id)
    origin = await db.get(Office, item.origin_id)
    post = await db.get(RosterPost, UUID(data["post_id"]))
    worker = await db.get(Employee, UUID(data["replacement_employee_id"]))
    return dict(
        **data,
        **item.assessment,
        id=item.id,
        status=item.status,
        office_name=site.name,
        office_timezone=site.timezone,
        origin_name=origin.name,
        post_name=post.name,
        employee_name=worker.full_name,
        needed_delta=int(data["kind"] == "additional"),
        can_decide=can_decide(ctx, item),
        created_at=item.created_at,
        history=item.history,
        bko_id=item.bko_id,
    )


async def notify(db, item, *, activated=False):
    users = {item.requested_by}
    if item.status not in ("active", "rejected"):
        site = item.origin_id if item.status == "origin" else item.office_id
        roles = {HR_ADMIN} if item.status in ("overtime", "review") else MANAGERS
        users.update(
            await db.scalars(
                select(User.id)
                .join(UserRole, UserRole.user_id == User.id)
                .join(Role, Role.id == UserRole.role_id)
                .where(
                    User.organization_id == item.organization_id,
                    User.is_active,
                    User.deleted_at.is_(None),
                    UserRole.organization_id == item.organization_id,
                    Role.name.in_(roles),
                    or_(
                        UserRole.office_id == site,
                        (Role.name == HR_ADMIN) & UserRole.office_id.is_(None),
                    ),
                )
            )
        )
    if activated or item.payload["emergency"]:
        people = [
            UUID(item.payload[key])
            for key in ("replacement_employee_id", "replaces_employee_id")
            if item.payload[key]
        ]
        users.update(
            await db.scalars(
                select(Employee.user_id).where(
                    Employee.id.in_(people),
                    Employee.organization_id == item.organization_id,
                    Employee.user_id.is_not(None),
                )
            )
        )
    for user in users:
        label = "BKO darurat" if item.payload["emergency"] else "BKO"
        action = "Penugasan diaktifkan." if activated else "Periksa status pengajuan."
        db.add(
            PolicyNotice(
                organization_id=item.organization_id,
                user_id=user,
                event=f"bko:{item.id}:{item.status}",
                message=f"{label} · {action}",
                email_pending=False,
            )
        )


@router.get("/offices")
async def offices(db: Database, ctx: Context):
    ctx.assert_read_only()
    query = select(Office).where(Office.status == "active", Office.deleted_at.is_(None))
    if not ctx.is_super_admin:
        query = query.where(Office.organization_id == ctx.organization_id)
    return [
        {"id": site.id, "name": site.name, "timezone": site.timezone}
        for site in await db.scalars(query.order_by(Office.name))
        if permitted(ctx, site.organization_id, site.id, READERS)
    ]


@router.post("/candidates")
async def choices(payload: Window, db: Database, ctx: Context):
    office = await service._get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    await validate_window(db, ctx, office, post, payload)
    return await candidates.candidates(db, ctx, office, post, payload)


@router.get("/requests")
async def queue(office_id: UUID, db: Database, ctx: Context):
    site = await service._get_office(db, ctx, office_id)
    if not permitted(ctx, site.organization_id, site.id, READERS):
        raise ForbiddenError("Akses pengajuan diperlukan.")
    query = select(BkoRequest).where(
        BkoRequest.organization_id == site.organization_id,
        or_(BkoRequest.office_id == site.id, BkoRequest.origin_id == site.id),
    )
    if not permitted(ctx, site.organization_id, site.id, MANAGERS):
        query = query.where(BkoRequest.requested_by == ctx.user.id)
    return [
        await present(db, ctx, row)
        for row in await db.scalars(query.order_by(BkoRequest.created_at.desc()).limit(100))
    ]


@router.post("/requests")
async def propose(payload: Proposal, request: Request, ctx: Context, db: Database):
    ctx.assert_read_only()
    if (payload.kind == "replacement") != bool(payload.replaces_employee_id):
        raise ValidationError("Jenis BKO tidak sesuai tugas asal.")
    site = await service._get_office(db, ctx, payload.office_id)
    if not permitted(ctx, site.organization_id, site.id, READERS):
        raise ForbiddenError("Akses pengajuan diperlukan.")
    await db.execute(select(Office.id).where(Office.id == site.id).with_for_update())
    data = payload.model_dump(mode="json")
    existing = await db.scalar(
        select(BkoRequest).where(
            BkoRequest.office_id == site.id, BkoRequest.idempotency_key == payload.idempotency_key
        )
    )
    if existing:
        if existing.requested_by != ctx.user.id or existing.payload != data:
            raise ConflictError("Referensi pengajuan sudah digunakan.")
        return await present(db, ctx, existing)
    if await db.scalar(
        select(BkoAssignment.id).where(
            BkoAssignment.office_id == site.id,
            BkoAssignment.idempotency_key == payload.idempotency_key,
        )
    ):
        raise ConflictError("Referensi BKO sudah digunakan.")
    office, impact = await check_proposal(db, ctx, payload)
    item = BkoRequest(
        organization_id=office.organization_id,
        office_id=office.id,
        origin_id=impact["origin_id"],
        requested_by=ctx.user.id,
        idempotency_key=payload.idempotency_key,
        payload=data,
        assessment=jsonable_encoder(impact),
    )
    item.status = stages(item)[0]
    db.add(item)
    await db.flush()
    await notify(db, item)
    await log_audit(
        db,
        ctx,
        action="bko.requested",
        resource_type="bko_request",
        resource_id=item.id,
        organization_id=office.organization_id,
        after={"stage": item.status, "kind": payload.kind, "emergency": payload.emergency},
        request=request,
    )
    result = await present(db, ctx, item)
    await db.commit()
    return result


@router.post("/requests/{request_id}/decision")
async def decide(request_id: UUID, payload: Decision, request: Request, ctx: Context, db: Database):
    ctx.assert_read_only()
    query = select(BkoRequest).where(BkoRequest.id == request_id)
    if not ctx.is_super_admin:
        query = query.where(BkoRequest.organization_id == ctx.organization_id)
    item = await db.scalar(query.with_for_update())
    if not item:
        raise NotFoundError("Pengajuan tidak ditemukan.")
    if item.status != payload.expected_status or item.status in ("active", "rejected"):
        raise ConflictError("Tahap pengajuan berubah.")
    if not can_decide(ctx, item):
        raise ForbiddenError("Tahap ini memerlukan pemeriksa lain yang berwenang.")
    proposal = Proposal.model_validate(item.payload)
    stage = item.status
    activated = False
    if stage == "review":
        if not payload.approved:
            raise ValidationError(
                "Catat hasil tinjauan tanpa membatalkan penugasan yang telah berlangsung."
            )
        item.status = "active"
    elif not payload.approved:
        item.status = "rejected"
    else:
        user = await db.scalar(
            select(User).where(
                User.id == item.requested_by, User.is_active, User.deleted_at.is_(None)
            )
        )
        if not user:
            raise ConflictError("Pengaju sudah tidak aktif.")
        author = await get_tenant_context(user=user, db=db)
        author.assert_read_only()
        _, impact = await check_proposal(db, author, proposal)
        if jsonable_encoder(impact) != item.assessment:
            raise ConflictError("Dampak penugasan berubah. Ajukan ulang.")
        steps = stages(item)
        if stage == steps[-1]:
            bko = await service.create_bko(db, ctx, proposal, request, authorization=item)
            item.bko_id = bko.id
            activated = True
            item.status = "review" if proposal.emergency else "active"
        else:
            item.status = steps[steps.index(stage) + 1]
    now = datetime.now(UTC)
    event = {
        "stage": stage,
        "approved": payload.approved,
        "reason": payload.reason,
        "decided_at": now.isoformat(),
        "actor_id": str(ctx.user.id),
        "response_seconds": int((now - item.created_at).total_seconds()),
    }
    item.history = [*item.history, event]
    await notify(db, item, activated=activated)
    await log_audit(
        db,
        ctx,
        action="bko.decided",
        resource_type="bko_request",
        resource_id=item.id,
        organization_id=item.organization_id,
        after=event,
        request=request,
    )
    result = await present(db, ctx, item)
    await db.commit()
    return result
