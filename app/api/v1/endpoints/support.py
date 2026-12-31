from datetime import UTC, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.device_management import require_step_up
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import Employee, EmployeeOffice, SupportEvent, SupportTicket, User
from app.permissions.context import HR_ADMIN, SUPERVISOR, TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.services.independent_review import digest

Context = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]
NEXT = {
    "new": ["assigned"],
    "assigned": ["processing"],
    "processing": ["waiting", "resolved"],
    "waiting": ["processing"],
    "resolved": ["reopened"],
    "reopened": ["processing"],
}


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/support/tickets", tags=["Support"], dependencies=[Depends(private)])


class Message(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    request_id: UUID
    message: str = Field(min_length=1, max_length=2000)


class Report(Message):
    category: Literal["access", "attendance", "schedule", "sync", "device", "other"]
    app_version: str | None = Field(default=None, pattern=r"^[0-9][a-zA-Z0-9.+-]{0,39}$")


class Reply(Message):
    revision: int = Field(ge=1)


class Transition(Reply):
    status: Literal["assigned", "processing", "waiting", "resolved", "reopened"]
    priority: Literal["normal", "high", "low"] | None = None


def visible(ctx, request, queue):
    org = ctx.organization_id
    query = select(SupportTicket).where(SupportTicket.organization_id == org)
    if not queue:
        return query.where(SupportTicket.reporter == ctx.user.id)
    audience, family, _ = request.state.session_scope
    if audience != "web" and (
        audience is not None
        or family
        or get_settings().web_mfa_enabled
        or get_settings().app_env.lower() not in {"development", "test"}
    ):
        raise HTTPException(403, "web_session_required")
    ctx.assert_read_only()
    query = query.where(SupportTicket.reporter != ctx.user.id)
    if ctx.is_super_admin:
        return query
    if ctx.user.id not in get_settings().support_handlers.get(org, set()):
        raise HTTPException(403, "support_permission_required")
    if any(g.name == HR_ADMIN and not g.office_id and g.organization_id == org for g in ctx.grants):
        return query
    if SUPERVISOR not in ctx.roles or not ctx.employee_id:
        raise HTTPException(403, "support_permission_required")
    sites = {
        g.office_id for g in ctx.grants if g.name == SUPERVISOR and g.office_id
    } or ctx.employee_office_ids
    reports = select(Employee.user_id).where(
        Employee.organization_id == org,
        Employee.deleted_at.is_(None),
        Employee.manager_id == ctx.employee_id,
    )
    if sites:
        reports = reports.join(EmployeeOffice, EmployeeOffice.employee_id == Employee.id).where(
            EmployeeOffice.organization_id == org,
            EmployeeOffice.office_id.in_(sites),
            EmployeeOffice.is_primary.is_(True),
        )
    return query.where(SupportTicket.reporter.in_(reports))


def summary(row, ctx, queue):
    mine = row.owner == ctx.user.id
    options = NEXT[row.status] if queue and (mine or row.owner is None) else []
    if not queue and row.status == "resolved":
        options = ["reopened"]
    return {
        "id": row.id,
        "number": "MB-" + row.id.hex.upper(),
        "status": row.status,
        "category": row.category,
        "priority": row.priority,
        "revision": row.revision,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "resolved_at": row.resolved_at,
        "app_version": row.app_version,
        "next": options,
        "can_reply": row.status != "resolved" and (not queue or mine),
    }


async def present(db, rows, ctx, queue):
    ids = {uid for row in rows for uid in (row.owner, row.reporter) if uid}
    names = dict(
        (
            await db.execute(
                select(User.id, User.full_name).where(
                    User.id.in_(ids), User.organization_id == ctx.organization_id
                )
            )
        ).all()
    )
    return [
        {
            **summary(row, ctx, queue),
            "owner": names.get(row.owner),
            "reporter": names.get(row.reporter),
        }
        for row in rows
    ]


@router.get("")
async def tickets(
    ctx: Context, db: Database, request: Request, queue: bool = False, offset: int = Query(0, ge=0)
):
    rows = (
        await db.scalars(
            visible(ctx, request, queue)
            .order_by(SupportTicket.updated_at.desc(), SupportTicket.id)
            .offset(offset)
            .limit(50)
        )
    ).all()
    return await present(db, rows, ctx, queue)


@router.get("/access")
async def access(ctx: Context, request: Request):
    try:
        visible(ctx, request, True)
    except HTTPException as exc:
        if exc.status_code != 403:
            raise
        return {"queue": False}
    return {"queue": True}


@router.get("/{ticket_id}")
async def detail(
    ticket_id: UUID, ctx: Context, db: Database, request: Request, queue: bool = False
):
    row = await db.scalar(visible(ctx, request, queue).where(SupportTicket.id == ticket_id))
    if not row:
        raise HTTPException(404, "unknown_ticket")
    events = await db.scalars(
        select(SupportEvent)
        .where(
            SupportEvent.organization_id == ctx.organization_id,
            SupportEvent.ticket_id == ticket_id,
            SupportEvent.revision <= row.revision,
        )
        .order_by(SupportEvent.revision)
    )
    (result,) = await present(db, [row], ctx, queue)
    result["history"] = [
        {
            "revision": e.revision,
            "message": e.message,
            "status": e.status,
            "priority": e.priority,
            "created_at": e.created_at,
            "sender": "reporter" if e.actor == row.reporter else "handler",
        }
        for e in events
    ]
    return result


async def write(db, ctx, request, body, queue=False, ticket_id=None):
    ctx.assert_read_only()
    if not get_settings().support_writes_enabled:
        raise HTTPException(503, "support_read_only")
    query = visible(ctx, request, queue)
    if queue:
        await require_step_up(db, ctx, request)
    org, actor = ctx.organization_id, ctx.user.id
    fingerprint = digest([ticket_id, queue, body.model_dump(mode="json")])
    await db.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
        {"key": f"support:{org}:{actor}:{body.request_id}"},
    )
    old = await db.scalar(
        select(SupportEvent).where(
            SupportEvent.organization_id == org,
            SupportEvent.actor == actor,
            SupportEvent.request_id == body.request_id,
        )
    )
    if old and old.fingerprint != fingerprint:
        raise HTTPException(409, "request_id_reused")
    now = datetime.now(UTC)
    if ticket_id or old:
        row = await db.scalar(
            query.where(SupportTicket.id == (ticket_id or old.ticket_id)).with_for_update()
        )
        if not row:
            raise HTTPException(404, "unknown_ticket")
        if old:
            return summary(row, ctx, queue)
        if row.revision != body.revision:
            raise HTTPException(409, "revision_changed")
        allowed = summary(row, ctx, queue)
        if isinstance(body, Transition):
            if body.status not in allowed["next"] or (not queue and body.priority):
                raise HTTPException(409, "invalid_transition")
            if body.status == "assigned":
                row.owner = actor
            row.priority = body.priority or row.priority
            row.status = body.status
            row.resolved_at = now if row.status == "resolved" else None
        elif not allowed["can_reply"]:
            raise HTTPException(409, "reply_not_allowed")
        row.revision += 1
        row.updated_at = now
    else:
        row = SupportTicket(
            organization_id=org,
            reporter=actor,
            category=body.category,
            app_version=body.app_version,
            status="new",
            revision=1,
            priority="normal",
            created_at=now,
            updated_at=now,
        )
        db.add(row)
    await db.flush()
    db.add(
        SupportEvent(
            organization_id=org,
            ticket_id=row.id,
            revision=row.revision,
            actor=actor,
            request_id=body.request_id,
            fingerprint=fingerprint,
            message=body.message,
            status=row.status,
            priority=row.priority,
            created_at=now,
        )
    )
    await log_audit(
        db,
        ctx,
        request=request,
        action="support." + type(body).__name__.lower(),
        resource_type="support_ticket",
        resource_id=row.id,
        organization_id=org,
        after={"revision": row.revision, "status": row.status, "priority": row.priority},
    )
    result = summary(row, ctx, queue)
    await db.commit()
    return result


@router.post("")
async def create(body: Report, ctx: Context, db: Database, request: Request):
    return await write(db, ctx, request, body)


@router.post("/{ticket_id}/replies")
async def reply(
    ticket_id: UUID, body: Reply, ctx: Context, db: Database, request: Request, queue: bool = False
):
    return await write(db, ctx, request, body, queue, ticket_id)


@router.post("/{ticket_id}/status")
async def transition(
    ticket_id: UUID,
    body: Transition,
    ctx: Context,
    db: Database,
    request: Request,
    queue: bool = False,
):
    return await write(db, ctx, request, body, queue, ticket_id)
