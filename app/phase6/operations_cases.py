"""Audited site shortage follow-up. A request cannot specify the size of a vacancy."""

from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import Office, OperationCasePolicy, Organization, Role, User
from app.models.entities import OperationCase as Case
from app.permissions.context import HR_ADMIN, KORLAP, OFFICE_ADMIN, SUPERVISOR, TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6 import dashboard_summary
from app.phase6.service_access import actor_line
from app.schemas.common import ServiceLine
from app.services.audit_service import log_audit

router = APIRouter(prefix="/admin/dashboard/cases", tags=["Operational cases"])
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]
LEVELS = (SUPERVISOR, KORLAP, OFFICE_ADMIN, HR_ADMIN)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    critical: int = Field(default=5, ge=1, le=5)
    high: int = Field(default=15, ge=1, le=1440)
    route: list[str] = Field(default_factory=lambda: list(LEVELS), min_length=4, max_length=4)


class Configure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    settings: Settings


def _delay(policy, priority):
    return timedelta(minutes=getattr(Settings.model_validate(policy), priority))


class Detect(BaseModel):
    model_config = ConfigDict(extra="forbid")
    office_id: UUID
    service_line: ServiceLine | None = None


class Action(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1)
    action: Literal["accept", "start", "submit", "verify", "return", "reopen", "takeover"]
    note: str = Field(min_length=3, max_length=500)
    evidence: str | None = Field(default=None, max_length=120)


def _scope(ctx, organization_id=None, office_id=None):
    ctx.assert_read_only()
    if not ctx.is_super_admin and not ctx.roles.intersection(LEVELS):
        raise ForbiddenError("Akses tindak lanjut lokasi diperlukan.")
    query = (
        select(Office.id)
        .join(Organization, Organization.id == Office.organization_id)
        .where(
            Office.deleted_at.is_(None),
            Organization.deleted_at.is_(None),
            Office.status == "active",
            Organization.status == "active",
        )
    )
    if not ctx.is_super_admin:
        grants = [
            g for g in ctx.grants if g.organization_id == ctx.organization_id and g.name in LEVELS
        ]
        query = query.where(Office.organization_id == ctx.organization_id)
        if not any(g.name == HR_ADMIN and g.office_id is None for g in grants):
            sites = {g.office_id for g in grants if g.office_id}
            if any(g.name == SUPERVISOR and not g.office_id for g in grants):
                sites.update(ctx.employee_office_ids)
            query = query.where(Office.id.in_(sites))
    if organization_id:
        query = query.where(Office.organization_id == organization_id)
    if office_id:
        query = query.where(Office.id == office_id)
    return query


async def _policy(db, office_id):
    row = await db.get(OperationCasePolicy, office_id)
    return {
        "revision": row.revision if row else 0,
        "settings": Settings.model_validate(row.settings if row else {}).model_dump(),
    }


def _can_configure(ctx, office_id):
    return ctx.is_super_admin or any(
        g.organization_id == ctx.organization_id
        and g.name == HR_ADMIN
        and g.office_id in (None, office_id)
        for g in ctx.grants
    )


@router.put("/policy/{office_id}")
async def configure(
    office_id: UUID, payload: Configure, request: Request, ctx: Actor, db: Database
):
    office = await db.scalar(
        select(Office).where(Office.id.in_(_scope(ctx, office_id=office_id))).with_for_update()
    )
    if not office or not _can_configure(ctx, office_id):
        raise ForbiddenError("Perlu akses HR di lokasi ini.")
    settings = payload.settings
    if set(settings.route) != set(LEVELS) or settings.high < settings.critical:
        raise ValidationError("Pilih empat peran berbeda dan prioritaskan masalah kritis.")
    old = await _policy(db, office.id)
    if old["revision"] != payload.revision:
        raise ConflictError("Pengaturan berubah. Muat ulang.")
    row = await db.get(OperationCasePolicy, office_id)
    if row is None:
        row = OperationCasePolicy(office_id=office_id, organization_id=office.organization_id)
        db.add(row)
    row.settings = settings.model_dump()
    row.revision = payload.revision + 1
    await log_audit(
        db,
        ctx,
        action="operations_case.policy",
        resource_type="office",
        resource_id=office.id,
        organization_id=office.organization_id,
        request=request,
        before=old,
        after={"revision": row.revision, "settings": row.settings},
    )
    await db.commit()
    return {"revision": row.revision}


def _manager(ctx, case):
    return ctx.is_super_admin or any(
        g.organization_id == case.organization_id
        and (
            (g.name == HR_ADMIN and g.office_id in (None, case.office_id))
            or (g.name in {OFFICE_ADMIN, KORLAP} and g.office_id == case.office_id)
        )
        for g in ctx.grants
    )


def _actions(ctx, case):
    mine = case.owner_id == ctx.user.id
    manager = _manager(ctx, case)
    if case.status == "new":
        return ["accept"]
    if case.status == "verification":
        return ["verify", "return"] if manager and not mine else []
    if case.status == "closed":
        return ["reopen"] if manager else []
    if not mine:
        return ["takeover"] if manager else []
    return ["start"] if case.status == "accepted" else ["submit"]


async def _notify(db, case):
    from app.phase6.operations_notify import candidates, enqueue_operational_notice

    recipients = candidates(
        case.organization_id, case.office_id, service=case.service_line
    ).with_only_columns(User.id)
    # Empty duty groups fall through, without conferring new roles.
    for role in Settings.model_validate(case.policy).route[case.level :]:
        ids = list(await db.scalars(recipients.where(Role.name == role).distinct()))
        if ids:
            for recipient in ids:
                await enqueue_operational_notice(
                    db,
                    case.organization_id,
                    case.office_id,
                    "case",
                    case.id,
                    recipient,
                    occurrence=str(case.revision),
                    service=case.service_line,
                    urgent=True,
                )
            return role
    return None


async def _record(db, case, action, now, *, ctx=None, request=None, note=None, evidence=None):
    case.revision += 1
    event = {
        "action": action,
        "at": now.isoformat(),
        "level": case.level,
        "status": case.status,
        "shortage": case.shortage,
    }
    if case.status == "new" and action in {"open", "reopen", "escalate"}:
        event["recipient_role"] = await _notify(db, case)
    await log_audit(
        db,
        ctx,
        action="operations_case." + action,
        resource_type="operations_case",
        resource_id=case.id,
        organization_id=case.organization_id,
        request=request,
        after={**event, "revision": case.revision},
    )
    case.history = [
        *case.history,
        {**event, "actor": ctx.user.full_name if ctx else None, "note": note, "evidence": evidence},
    ]


async def _open(db, ctx, request, office, shortages, now, critical=None, *, published=False):
    if not shortages:
        return
    policy = (await _policy(db, office.id))["settings"]
    for (day, line, shift), count in sorted(shortages.items()):
        priority = "critical" if (day, line, shift) in (critical or ()) else "high"
        new_id = uuid4()
        await db.execute(
            insert(Case)
            .values(
                id=new_id,
                office_id=office.id,
                organization_id=office.organization_id,
                service_line=line,
                duty_date=day,
                shift_key=shift,
                shortage=count,
                priority=priority,
                status="new",
                opened_at=now,
                due_at=now + _delay(policy, priority),
                policy=policy,
                level=0,
                revision=0,
                history=[],
            )
            .on_conflict_do_nothing(constraint="uq_operations_case")
        )
        case = await db.scalar(
            select(Case)
            .where(
                Case.organization_id == office.organization_id,
                Case.office_id == office.id,
                Case.service_line == line,
                Case.duty_date == day,
                Case.shift_key == shift,
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if new_id == case.id:
            action = "open"
        elif case.status == "closed":
            if not published:
                continue  # An explicit, reviewed reopen is required after verification.
            _reset(case, now)
            action = "reopen"
        elif case.shortage != count or (priority == "critical" and case.priority != priority):
            action = "update"
        else:
            continue
        case.shortage = count
        if priority == "critical":
            case.priority = priority
            if case.due_at:
                case.due_at = min(case.due_at, now + _delay(case.policy, "critical"))
        await _record(db, case, action, now, ctx=ctx, request=request)
    await db.flush()


async def from_publication(db, ctx, request, office, rows, now):
    shortages = Counter()
    for row in rows:
        shortages[date.fromisoformat(row["date"]), row["service_line"], row["shift_id"]] += row[
            "shortage"
        ]
    await _open(db, ctx, request, office, shortages, now, published=True)


async def escalate_due(db, *, now=None) -> int:
    """Claim each overdue transition once. Commit belongs to the queue worker."""
    now = now or datetime.now(UTC)
    due = list(
        await db.scalars(
            select(Case)
            .where(
                Case.status == "new",
                Case.responded_at.is_(None),
                Case.due_at <= now,
                Case.level < len(LEVELS) - 1,
            )
            .order_by(Case.due_at, Case.id)
            .limit(100)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
    )
    for case in due:
        case.level += 1
        case.due_at = (
            now + _delay(case.policy, case.priority) if case.level + 1 < len(LEVELS) else None
        )
        await _record(db, case, "escalate", now)
    await db.flush()
    return len(due)


def _reset(case, now):
    case.status = "new"
    case.level = 0
    case.owner_id = case.responded_at = case.closed_at = None
    case.due_at = now + _delay(case.policy, case.priority)


@router.post("")
async def detect(
    payload: Detect,
    request: Request,
    ctx: Actor,
    db: Database,
):
    office = await db.scalar(
        select(Office).where(Office.id.in_(_scope(ctx, office_id=payload.office_id)))
    )
    if not office:
        raise ForbiddenError("Lokasi di luar cakupan.")
    now = datetime.now(UTC)
    payload.service_line = await actor_line(db, ctx, payload.service_line)
    day = now.astimezone(local_zone(office.timezone)).date()
    _, workforce, _ = dashboard_summary._employee_scopes(
        ctx, office.organization_id, payload.service_line, office.id
    )
    *_, running = await dashboard_summary.roster_coverage(
        db, workforce, {office.id}, day - timedelta(days=1), day, now, payload.service_line
    )
    groups = defaultdict(list)
    for row in running:
        shift = str(row["shift_id"] or row["starts_at"].isoformat())
        groups[row["duty_date"], row["service_line"], shift].append(row)
    shortages = {}
    critical = set()
    for key, rows in groups.items():
        stats = dashboard_summary.site_run_stats(rows, office.scheduling_policy, now)
        if stats["shortfall"]:
            shortages[key] = stats["shortfall"]
            if any(
                t.get("critical") and t["service_line"] == key[1] and t["shift_id"] == key[2]
                for t in office.scheduling_policy.get("staffing_targets", [])
            ):
                critical.add(key)
    await _open(db, ctx, request, office, shortages, now, critical)
    await db.commit()
    return {"count": len(shortages)}


@router.get("")
async def list_cases(
    ctx: Actor,
    db: Database,
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    service_line: ServiceLine | None = None,
    closed: bool = False,
    page: int = Query(default=1, ge=1, le=10000),
):
    q = (
        select(Case, Office.name, User.full_name)
        .join(Office, Case.office_id == Office.id)
        .outerjoin(User, User.id == Case.owner_id)
        .where(
            Case.office_id.in_(_scope(ctx, organization_id, office_id)),
            Case.organization_id == Office.organization_id,
            Case.closed_at.is_not(None) if closed else Case.closed_at.is_(None),
        )
    )
    service_line = await actor_line(db, ctx, service_line)
    if service_line:
        q = q.where(Case.service_line == service_line)
    rows = (
        await db.execute(
            q.order_by(Case.priority, Case.opened_at.desc(), Case.id)
            .offset((page - 1) * 10)
            .limit(11)
        )
    ).all()
    can_configure = (
        office_id
        and _can_configure(ctx, office_id)
        and await db.scalar(_scope(ctx, organization_id, office_id))
    )
    return {
        "policy": await _policy(db, office_id) if can_configure else None,
        "more": len(rows) > 10,
        "items": [
            {
                "id": c.id,
                "site": site,
                "service_line": c.service_line,
                "date": c.duty_date,
                "shortage": c.shortage,
                "status": c.status,
                "priority": c.priority,
                "owner": owner,
                "level": c.level,
                "revision": c.revision,
                "actions": _actions(ctx, c),
                "responded_at": c.responded_at,
                "due_at": c.due_at,
                "history": c.history,
            }
            for c, site, owner in rows[:10]
        ],
    }


@router.post("/{case_id}")
async def transition(
    case_id: UUID,
    payload: Action,
    request: Request,
    ctx: Actor,
    db: Database,
):
    case = await db.scalar(
        select(Case).where(Case.id == case_id, Case.office_id.in_(_scope(ctx))).with_for_update()
    )
    if not case:
        raise NotFoundError("Masalah tidak ditemukan.")
    await actor_line(db, ctx, case.service_line)
    if payload.revision != case.revision:
        raise ConflictError("Masalah berubah. Muat ulang sebelum bertindak.")
    action = payload.action
    if action not in _actions(ctx, case):
        raise ForbiddenError("Tindakan tidak tersedia untuk akun atau tahap ini.")
    if len(payload.note.strip()) < 3:
        raise ValidationError("Isi catatan tindakan.")
    now = datetime.now(UTC)
    if action == "reopen":
        _reset(case, now)
    elif action in {"accept", "takeover"}:
        case.owner_id = ctx.user.id
        case.status = "accepted"
        case.responded_at = case.responded_at or now
        case.due_at = None
    elif action in {"start", "return"}:
        case.status = "working"
    elif action == "submit":
        case.status = "verification"
    else:
        case.status = "closed"
        case.closed_at = now
    await _record(
        db,
        case,
        action,
        now,
        ctx=ctx,
        request=request,
        note=payload.note.strip(),
        evidence=(payload.evidence or "").strip() or None,
    )
    await db.commit()
    return {"status": case.status}
