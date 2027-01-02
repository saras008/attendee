"""Active-contract security operations. Authorization is checked on every read and write."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.guard.service import COMMAND_ROLES
from app.models.entities import AttendanceRecord, Employee
from app.models.entities import RosterAssignment as Duty
from app.models.entities import RosterPost as Post
from app.models.security_journal import SecurityEntry as Entry
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.service_access import require_service
from app.services.audit_service import log_audit

router = APIRouter(prefix="/guard/security", tags=["Security"])
DB = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Policy(Input):
    version: int = Field(ge=0)
    minimum: int = Field(ge=1, le=100)
    critical: bool = False
    method: Literal["attendance", "leader"] = "attendance"
    interval_minutes: int = Field(ge=0, le=720, default=0)
    instructions: str = Field(max_length=500, default="")


async def scope(db, ctx, office_id, write=False):
    office = await require_service(db, ctx, office_id, "security")
    if write:
        ctx.assert_read_only()
    if not (
        ctx.is_super_admin
        or any(
            g.name in COMMAND_ROLES
            and g.organization_id == office.organization_id
            and (g.office_id == office.id or g.name == "hr_admin" and g.office_id is None)
            for g in ctx.grants
        )
    ):
        raise ForbiddenError("Kewenangan pengelola Security diperlukan.")
    return office


def history(office, kind):
    return select(Entry).where(
        Entry.kind == kind,
        Entry.office_id == office.id,
        Entry.organization_id == office.organization_id,
    )


async def last(db, office, kind, subject):
    return await db.scalar(
        history(office, kind)
        .where(Entry.subject == subject)
        .order_by(Entry.version.desc())
        .limit(1)
    )


async def append(db, office, kind, subject, version, details, ctx, request):
    entry = await db.scalar(
        insert(Entry)
        .values(
            organization_id=office.organization_id,
            office_id=office.id,
            kind=kind,
            subject=subject,
            version=version + 1,
            actor_id=ctx.user.id,
            details=details,
        )
        .on_conflict_do_nothing(constraint="uq_security_version")
        .returning(Entry)
    )
    if not entry:
        raise ConflictError("Catatan berubah. Perbarui sebelum melanjutkan.")
    await log_audit(
        db,
        ctx,
        action="security." + kind,
        resource_type="security_journal",
        resource_id=entry.id,
        organization_id=office.organization_id,
        after={"version": entry.version, "subject": str(subject)},
        request=request,
    )
    await db.commit()
    return {"subject": subject, "version": version + 1}


def posts(office):
    return select(Post).where(
        Post.office_id == office.id,
        Post.organization_id == office.organization_id,
        Post.status == "active",
        Post.service_line == "security",
    )


def duties(office, now):
    return (
        select(Duty, Employee.full_name)
        .join(
            Employee,
            and_(
                Employee.id == Duty.employee_id,
                Employee.organization_id == office.organization_id,
                Employee.status == "active",
                Employee.deleted_at.is_(None),
            ),
        )
        .join(
            AttendanceRecord,
            and_(
                AttendanceRecord.id == Duty.attendance_record_id,
                AttendanceRecord.organization_id == Duty.organization_id,
                AttendanceRecord.employee_id == Duty.employee_id,
                AttendanceRecord.office_id == Duty.office_id,
                AttendanceRecord.attendance_status.in_(["present", "late"]),
                AttendanceRecord.approval_status.is_distinct_from("pending"),
                AttendanceRecord.approval_status.is_distinct_from("rejected"),
                AttendanceRecord.assignment_review_required.is_(False),
                AttendanceRecord.actual_check_in <= now,
                AttendanceRecord.actual_check_out.is_(None),
            ),
        )
        .where(
            Duty.office_id == office.id,
            Duty.organization_id == office.organization_id,
            Duty.service_line == "security",
            Duty.status == "checked_in",
            Duty.planned_start <= now,
            Duty.planned_end > now,
        )
    )


def valid_confirmation(policy, confirmation, now):
    if not policy or policy.details["method"] == "attendance":
        return True
    if not confirmation or confirmation.details["policy"] != str(policy.id):
        return False
    minutes = policy.details["interval_minutes"]
    return not minutes or now < confirmation.created_at + timedelta(minutes=minutes)


@router.get("/{office_id}/posts")
async def board(office_id: UUID, ctx: Actor, db: DB, response: Response):
    office = await scope(db, ctx, office_id)
    now = datetime.now(UTC)
    rows = (await db.execute(duties(office, now))).all()
    policies = {
        p.subject: p
        for p in await db.scalars(
            history(office, "policy")
            .distinct(Entry.subject)
            .order_by(Entry.subject, Entry.version.desc())
        )
    }
    confirmations = {
        p.subject: p
        for p in await db.scalars(
            history(office, "confirmation")
            .where(Entry.subject.in_([r.id for r, _ in rows]))
            .distinct(Entry.subject)
            .order_by(Entry.subject, Entry.version.desc())
        )
    }
    result = []
    for post in await db.scalars(posts(office).order_by(Post.name)):
        rule = policies.get(post.id)
        policy = (
            rule.details if rule else Policy(version=0, minimum=1).model_dump(exclude={"version"})
        )
        people = [
            {
                "assignment_id": d.id,
                "name": name,
                "confirmed": valid_confirmation(rule, confirmations.get(d.id), now),
            }
            for d, name in rows
            if d.post_id == post.id
        ]
        filled = sum(p["confirmed"] for p in people)
        result.append(
            dict(
                id=post.id,
                name=post.name,
                version=rule.version if rule else 0,
                people=people,
                filled=filled,
                shortage=max(0, policy["minimum"] - filled),
                **policy,
            )
        )
    response.headers["Cache-Control"] = "no-store"
    return result


@router.put("/{office_id}/posts/{post_id}")
async def configure(
    office_id: UUID, post_id: UUID, body: Policy, ctx: Actor, db: DB, request: Request
):
    office = await scope(db, ctx, office_id, True)
    if not ctx.can_manage_office(office.organization_id, office_id):
        raise ForbiddenError("Pengelola lokasi diperlukan.")
    if not await db.scalar(posts(office).where(Post.id == post_id).with_for_update()):
        raise NotFoundError("Pos tidak tersedia.")
    return await append(
        db,
        office,
        "policy",
        post_id,
        body.version,
        body.model_dump(exclude={"version"}),
        ctx,
        request,
    )


@router.post("/{office_id}/confirm/{assignment_id}")
async def confirm(office_id: UUID, assignment_id: UUID, ctx: Actor, db: DB, request: Request):
    office = await scope(db, ctx, office_id, True)
    now = datetime.now(UTC)
    duty = await db.scalar(
        duties(office, now).where(Duty.id == assignment_id).with_for_update(of=Duty)
    )
    if not duty or duty.employee_id == ctx.employee_id:
        raise ConflictError("Konfirmasi memerlukan petugas lain yang hadir dan bertugas.")
    if not await db.scalar(posts(office).where(Post.id == duty.post_id).with_for_update()):
        raise NotFoundError("Pos tidak tersedia.")
    policy = await last(db, office, "policy", duty.post_id)
    previous = await last(db, office, "confirmation", assignment_id)
    if valid_confirmation(policy, previous, now):
        raise ConflictError("Pos tidak memerlukan konfirmasi saat ini.")
    return await append(
        db,
        office,
        "confirmation",
        assignment_id,
        previous.version if previous else 0,
        {"policy": str(policy.id)},
        ctx,
        request,
    )


class Note(Input):
    subject: UUID
    version: int = Field(ge=0)
    post_id: UUID
    category: Literal["shift", "handover", "finding", "inventory"]
    detail: str = Field(min_length=3, max_length=500)
    inventory: str = Field(max_length=300, default="")
    keys: str = Field(max_length=180, default="")
    evidence: str = Field(max_length=100, default="")
    unresolved: bool = False


class Incident(Input):
    subject: UUID
    version: int = Field(ge=0)
    post_id: UUID
    category: Literal[
        "loss",
        "damage",
        "intrusion",
        "disturbance",
        "accident",
        "fire",
        "medical",
        "disaster",
        "suspicious",
        "other",
    ]
    priority: Literal["normal", "high", "critical"]
    detail: str = Field(min_length=3, max_length=1200)
    evidence: str = Field(min_length=1, max_length=120)
    action: str = Field(min_length=3, max_length=500)
    outcome: str = Field(min_length=1, max_length=500)
    investigation: str = Field(max_length=500, default="")


async def revision(db, office, kind, body, ctx, request):
    post = await db.scalar(posts(office).where(Post.id == body.post_id))
    if not post:
        raise NotFoundError("Pos tidak tersedia.")
    prior = await last(db, office, kind, body.subject)
    if (prior.version if prior else 0) != body.version:
        raise ConflictError("Riwayat berubah. Buka kembali catatan terbaru.")
    if prior and prior.details["post_id"] != str(post.id):
        raise ConflictError("Lokasi dan pos catatan tidak dapat dipindah.")
    details = body.model_dump(mode="json", exclude={"version", "subject"})
    details.update(post_name=post.name, author=ctx.user.full_name)
    if kind == "incident":
        details.update(approved=False, number=f"INS-{body.subject}")
    return await append(db, office, kind, body.subject, body.version, details, ctx, request)


@router.post("/{office_id}/book")
async def book(office_id: UUID, body: Note, ctx: Actor, db: DB, request: Request):
    return await revision(db, await scope(db, ctx, office_id, True), "book", body, ctx, request)


@router.post("/{office_id}/incident")
async def incident(office_id: UUID, body: Incident, ctx: Actor, db: DB, request: Request):
    return await revision(db, await scope(db, ctx, office_id, True), "incident", body, ctx, request)


@router.post("/{office_id}/approve/{subject}")
async def approve(
    office_id: UUID, subject: UUID, version: int, ctx: Actor, db: DB, request: Request
):
    office = await scope(db, ctx, office_id, True)
    if not ctx.can_manage_office(office.organization_id, office.id):
        raise ForbiddenError("Persetujuan pengelola diperlukan.")
    current = await last(db, office, "incident", subject)
    if not current or current.version != version or current.details["approved"]:
        raise ConflictError("Laporan tidak menunggu persetujuan versi ini.")
    if current.actor_id == ctx.user.id:
        raise ForbiddenError("Peninjau kedua diperlukan.")
    return await append(
        db,
        office,
        "incident",
        subject,
        version,
        {**current.details, "approved": True, "reviewer": ctx.user.full_name},
        ctx,
        request,
    )


@router.get("/{office_id}/history/{kind}")
async def records(
    office_id: UUID,
    kind: Literal["book", "incident", "gap"],
    ctx: Actor,
    db: DB,
    response: Response,
    subject: UUID | None = None,
):
    office = await scope(db, ctx, office_id)
    response.headers["Cache-Control"] = "no-store"
    stmt = history(office, kind)
    if subject:
        stmt = stmt.where(Entry.subject == subject).order_by(Entry.version.desc())
    else:
        keys = (
            stmt.with_only_columns(Entry.id)
            .distinct(Entry.subject)
            .order_by(Entry.subject, Entry.version.desc())
        )
        stmt = stmt.where(Entry.id.in_(keys)).order_by(Entry.created_at.desc())
    return [
        {"subject": e.subject, "version": e.version, "at": e.created_at, "details": e.details}
        for e in await db.scalars(stmt.limit(100))
    ]


@router.get("/{office_id}/visitors")
async def visitors(office_id: UUID, ctx: Actor, db: DB, response: Response):
    from app.models.entities import VisitorLog as Visitor

    office = await scope(db, ctx, office_id)
    response.headers["Cache-Control"] = "no-store"
    return [
        {
            "id": v.id,
            "name": v.visitor_name,
            "host": v.host_name,
            "badge": v.badge,
            "vehicle": v.vehicle,
            "admission": v.admission,
            "at": v.checked_in_at,
        }
        for v in await db.scalars(
            select(Visitor)
            .where(
                Visitor.office_id == office.id,
                Visitor.organization_id == office.organization_id,
                Visitor.checked_out_at.is_(None),
            )
            .order_by(Visitor.checked_in_at)
        )
    ]


class Admission(Input):
    request_id: UUID
    visitor_name: str = Field(min_length=1, max_length=150)
    host_name: str = Field(min_length=1, max_length=150)
    purpose: str = Field(min_length=1, max_length=500)
    badge: str | None = Field(default=None, max_length=24)
    vehicle: str | None = Field(default=None, max_length=24)
    admission: Literal["host", "supervisor"]


@router.post("/{office_id}/visitors")
async def admit(office_id: UUID, ctx: Actor, db: DB, body: Admission, request: Request):
    from app.guard.schemas import VisitorLogCreate
    from app.guard.service import create_visitor_log

    await scope(db, ctx, office_id, True)
    item = await create_visitor_log(
        db, ctx, VisitorLogCreate(office_id=office_id, **body.model_dump()), request
    )
    key = item.id
    await db.commit()
    return {"id": key}


@router.post("/{office_id}/exit/{visitor_id}")
async def checkout(office_id: UUID, visitor_id: UUID, ctx: Actor, db: DB, request: Request):
    from app.guard.service import checkout_visitor
    from app.models.entities import VisitorLog

    office = await scope(db, ctx, office_id, True)
    if not await db.scalar(
        select(VisitorLog.id).where(
            VisitorLog.id == visitor_id,
            VisitorLog.office_id == office.id,
            VisitorLog.organization_id == office.organization_id,
        )
    ):
        raise NotFoundError("Kunjungan tidak ditemukan.")
    await checkout_visitor(db, ctx, visitor_id, request)
    await db.commit()
    return {"id": visitor_id}


@router.get("/{office_id}/emergency")
async def emergency(office_id: UUID, ctx: Actor, db: DB, response: Response):
    from app.guard.service import SOS_TERMINAL
    from app.models.entities import PolicyNotice, SosEvent

    office = await scope(db, ctx, office_id)
    response.headers["Cache-Control"] = "no-store"
    items = []
    now = datetime.now(UTC)
    events = (
        await db.execute(
            select(SosEvent, Employee.full_name)
            .join(
                Employee,
                and_(
                    Employee.id == SosEvent.employee_id,
                    Employee.organization_id == SosEvent.organization_id,
                ),
            )
            .where(
                SosEvent.office_id == office.id,
                SosEvent.organization_id == office.organization_id,
                SosEvent.status.not_in(SOS_TERMINAL),
                Employee.service_line == "security",
            )
            .order_by(SosEvent.server_received_at)
        )
    ).all()
    for event, name in events:
        notices = list(
            await db.scalars(
                select(PolicyNotice).where(
                    PolicyNotice.organization_id == office.organization_id,
                    PolicyNotice.event.in_([f"sos:{event.id}", f"sos:{event.id}:escalated"]),
                )
            )
        )
        pending = [n for n in notices if n.push_pending]
        push = "Tidak ada penerima" if not notices else "Terkirim"
        if pending:
            push = (
                "Terhambat"
                if any(n.push_after or n.created_at < now - timedelta(seconds=15) for n in pending)
                else "Antrean"
            )
        post = await db.scalar(
            select(Post.name)
            .join(Duty, Duty.post_id == Post.id)
            .where(
                Duty.employee_id == event.employee_id,
                Duty.organization_id == office.organization_id,
                Duty.office_id == office.id,
                Duty.planned_start <= event.triggered_at,
                Duty.planned_end > event.triggered_at,
                Duty.status.in_(["assigned", "checked_in", "checked_out", "completed"]),
                Post.office_id == office.id,
            )
        )
        items.append(
            {
                "id": event.id,
                "name": name,
                "post": post,
                "status": event.status,
                "at": event.server_received_at,
                "response_seconds": (
                    event.acknowledged_at - event.server_received_at
                ).total_seconds()
                if event.acknowledged_at
                else None,
                "latitude": event.latitude,
                "longitude": event.longitude,
                "push": push,
                "escalated": bool(await last(db, office, "escalation", event.id)),
            }
        )
    return items


class Reason(Input):
    reason: str = Field(min_length=3, max_length=300)


@router.post("/{office_id}/escalate/{event_id}")
async def manual(
    office_id: UUID, event_id: UUID, body: Reason, ctx: Actor, db: DB, request: Request
):
    from app.guard.security_worker import alarm
    from app.guard.service import SOS_TERMINAL
    from app.models.entities import SosEvent

    office = await scope(db, ctx, office_id, True)
    event = await db.scalar(
        select(SosEvent)
        .join(Employee, Employee.id == SosEvent.employee_id)
        .where(
            SosEvent.id == event_id,
            SosEvent.office_id == office.id,
            SosEvent.organization_id == office.organization_id,
            SosEvent.status.not_in(SOS_TERMINAL),
            Employee.service_line == "security",
            Employee.organization_id == office.organization_id,
        )
        .with_for_update(of=SosEvent)
    )
    if not event or not await alarm(db, event, "escalation", body.model_dump(), ctx.user.id):
        raise ConflictError("SOS tidak aktif atau sudah dieskalasi.")
    await log_audit(
        db,
        ctx,
        action="security.escalation",
        resource_type="sos_event",
        resource_id=event_id,
        organization_id=office.organization_id,
        request=request,
    )
    await db.commit()
    return {"escalated": True}
