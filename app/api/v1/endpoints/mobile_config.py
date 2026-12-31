import json
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.device_management import admin_scope, require_step_up
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.entities import (
    Employee,
    EmployeeOffice,
    Office,
    Organization,
    User,
)
from app.models.entities import MobileRevision as Revision
from app.models.entities import RosterAssignment as Duty
from app.permissions.context import TenantContext
from app.permissions.dependencies import require_org_admin
from app.services import mobile_updates
from app.services.audit_service import log_audit
from app.services.independent_review import digest, require_review
from app.services.mobile_branding import check_branding, review_settings
from app.services.mobile_config import FEATURES, SERVICES, latest, personal, resolve

Admin = Annotated[TenantContext, Depends(require_org_admin)]
Database = Annotated[AsyncSession, Depends(get_db)]


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(tags=["Mobile configuration"], dependencies=[Depends(private)])
ADMIN = "/admin/mobile-config"
FIELDS = {
    "platform": ("minimum_version", r"\d{1,6}\.\d{1,6}\.\d{1,6}"),
    "organization": ("branding", r"[^\r\n]{1,80}"),
    "office": ("emergency", r"\+?[0-9]{3,15}"),
}


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    scope: str = Field(max_length=120)
    base: int = Field(ge=0)
    reason: str = Field(min_length=3, max_length=500)
    values: dict[str, StrictBool | str] | None = None
    restore: int | None = Field(default=None, ge=0)


class Apply(Proposal):
    fingerprint: str = Field(min_length=64, max_length=64)


@router.get("/config/mobile")
async def mine(request: Request, user: Annotated[User, Depends(get_current_user)], db: Database):
    result = await personal(db, user)
    result["update"] = await mobile_updates.decision(db, user, request.state.session_scope[2])
    return result


@router.get(ADMIN + "/scopes")
async def scopes(ctx: Admin, db: Database):
    available = {"platform": "Platform"} if ctx.is_super_admin else {}
    orgs = dict(
        (
            await db.execute(
                select(Organization.id, Organization.name)
                .where(admin_scope(ctx, Organization.id), Organization.deleted_at.is_(None))
                .order_by(Organization.name)
            )
        ).all()
    )
    for oid, name in orgs.items():
        available[f"organization:{oid}"] = name
        for service in SERVICES:
            available[f"service:{oid}:{service}"] = f"{name} · {service}"
    for site in await db.scalars(
        select(Office)
        .where(Office.organization_id.in_(orgs), Office.deleted_at.is_(None))
        .order_by(Office.name)
    ):
        available[f"office:{site.organization_id}:{site.id}"] = (
            f"{orgs[site.organization_id]} · {site.name}"
        )
    return available


async def context(db, ctx, scope):
    if scope not in await scopes(ctx, db):
        raise HTTPException(404, "unknown_scope")
    parts = scope.split(":")
    org = UUID(parts[1]) if len(parts) > 1 else None
    chain = list(dict.fromkeys(["platform", *([f"organization:{org}"] if org else []), scope]))
    return org, chain, await latest(db, chain)


@router.get(ADMIN)
async def read(scope: str, ctx: Admin, db: Database):
    _, chain, rows = await context(db, ctx, scope)
    history = await db.scalars(
        select(Revision).where(Revision.scope == scope).order_by(Revision.version.desc())
    )
    current = rows.get(scope)
    return {
        "base": current.version if current else 0,
        "values": current.settings if current else {},
        "effective": resolve(chain, rows),
        "history": list(history),
    }


async def impact(db, scope, org):
    sites = select(Office.id).where(Office.deleted_at.is_(None))
    people = select(Employee.id).where(Employee.deleted_at.is_(None), Employee.status == "active")
    duties = select(Duty.id).where(
        Duty.status.in_(("assigned", "checked_in")), Duty.planned_end > func.now()
    )
    if org:
        sites = sites.where(Office.organization_id == org)
        people = people.where(Employee.organization_id == org)
        duties = duties.where(Duty.organization_id == org)
    if scope.startswith("office:"):
        site = UUID(scope.split(":")[2])
        sites = sites.where(Office.id == site)
        duties = duties.where(Duty.office_id == site)
        people = people.where(
            Employee.id.in_(
                select(EmployeeOffice.employee_id).where(
                    EmployeeOffice.organization_id == org, EmployeeOffice.office_id == site
                )
            )
        )
    if scope.startswith("service:"):
        service = scope.split(":")[2]
        duties = duties.where(Duty.service_line == service)
        people = people.where(Employee.service_line == service)
        sites = sites.where(
            Office.id.in_(
                select(EmployeeOffice.office_id).where(
                    EmployeeOffice.organization_id == org, EmployeeOffice.employee_id.in_(people)
                )
            )
            | Office.id.in_(duties.with_only_columns(Duty.office_id))
        )
    people = people.union(duties.with_only_columns(Duty.employee_id))

    async def count(query):
        return await db.scalar(select(func.count()).select_from(query.subquery()))

    return {
        "employees": await count(people),
        "offices": await count(sites),
        "assignments": await count(duties),
    }


async def simulate(db, ctx, p):
    ctx.assert_read_only()
    org, chain, rows = await context(db, ctx, p.scope)
    current = rows.get(p.scope)
    if p.base != (current.version if current else 0):
        raise HTTPException(409, "revision_changed")
    if (p.restore is None) == (p.values is None):
        raise HTTPException(422, "choose_values_or_restore")
    values = p.values
    if p.restore is not None:
        values = (
            {}
            if not p.restore
            else await db.scalar(
                select(Revision.settings).where(
                    Revision.scope == p.scope, Revision.version == p.restore
                )
            )
        )
        if values is None:
            raise HTTPException(404, "unknown_revision")
    field, pattern = FIELDS.get(p.scope.split(":")[0], (None, ""))
    if p.scope == "platform":
        mobile_updates.validate_policy(values, current.settings if current else {})
    for key, value in values.items():
        if check_branding(p.scope.split(":")[0], key, value):
            continue
        if p.scope == "platform" and key in mobile_updates.FIELDS:
            continue
        if key in FEATURES and type(value) is bool:
            continue
        if key != field or not isinstance(value, str) or not re.fullmatch(pattern, value):
            raise HTTPException(422, "invalid_mobile_setting")
    before = current.settings if current else {}
    if values == before:
        raise HTTPException(422, "unchanged")
    counts = await impact(db, p.scope, org)
    data = [
        str(ctx.user.id),
        p.scope,
        p.reason,
        p.restore,
        values,
        counts,
        {key: row.version for key, row in rows.items()},
    ]
    fingerprint = digest(data)
    rows[p.scope] = Revision(scope=p.scope, settings=values)
    return {
        "before": before,
        "after": values,
        "effective": resolve(chain, rows),
        "impact": counts,
        "fingerprint": fingerprint,
    }


@router.post(ADMIN + "/preview")
async def preview(p: Proposal, ctx: Admin, db: Database):
    return await simulate(db, ctx, p)


@router.post(ADMIN + "/apply")
async def apply(p: Apply, request: Request, ctx: Admin, db: Database):
    await require_step_up(db, ctx, request)
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtext('mobile-revisions'))"))
    result = await simulate(db, ctx, p)
    if p.fingerprint != result["fingerprint"]:
        raise HTTPException(409, "preview_changed")
    org = UUID(p.scope.split(":")[1]) if p.scope != "platform" else None
    await require_review(
        db,
        ctx,
        "Konfigurasi mobile",
        p.scope,
        p.fingerprint,
        f"{p.scope} · {json.dumps(review_settings(result['before']), ensure_ascii=False)} → "
        f"{json.dumps(review_settings(result['after']), ensure_ascii=False)} · {p.reason}",
        org=org,
        global_only=org is None,
    )
    row = Revision(
        scope=p.scope,
        settings=result["after"],
        actor=ctx.user.id,
        reason=p.reason,
        restored_from=p.restore,
    )
    db.add(row)
    await db.flush()
    await log_audit(
        db,
        ctx,
        request=request,
        action="mobile_config.apply",
        resource_type="mobile_config",
        organization_id=org,
        before=review_settings(result["before"]),
        after={
            "scope": p.scope,
            "version": row.version,
            "restored_from": p.restore,
            "settings": review_settings(row.settings),
            "reason": p.reason,
        },
    )
    response = {"version": row.version, "activated_at": row.activated_at}
    await db.commit()
    return response


@router.get(ADMIN + "/health/{organization_id}/{source}")
async def mobile_health(organization_id: UUID, source: str, ctx: Admin, db: Database):
    from datetime import UTC, datetime

    from sqlalchemy.exc import SQLAlchemyError

    from app.services import mobile_health as health

    sources = {
        "devices": health.devices,
        "attendance": health.attendance,
        "sync": health.sync,
        "incidents": health.incidents,
    }
    if source not in sources or not await db.scalar(
        select(Organization.id).where(
            Organization.id == organization_id,
            Organization.deleted_at.is_(None),
            admin_scope(ctx, Organization.id),
        )
    ):
        raise HTTPException(404, "unknown_scope")
    now = datetime.now(UTC)
    try:
        data = await sources[source](db, organization_id, now)
    except (SQLAlchemyError, TimeoutError) as exc:
        raise HTTPException(503, "mobile_health_unavailable") from exc
    return {"checked_at": now, **data}


class QueueReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    binding: UUID
    pending: int = Field(ge=0, le=100000, strict=True)
    age_seconds: int = Field(ge=0, le=31536000, strict=True)
    retry_id: UUID | None = None
    last_attempt_age_seconds: int | None = Field(default=None, ge=0, le=31536000, strict=True)
    error_category: Literal["timeout", "storage", "receipt", "other"] | None = None


@router.post("/devices/queue-report")
async def report_queue(
    payload: QueueReport,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
    db: Database,
):
    from datetime import timedelta
    from uuid import uuid4

    from app.models.entities import PersonalBinding as Binding
    from app.models.entities import utcnow
    from app.services.mobile_push import active_family

    audience, family, binding = request.state.session_scope
    if audience != "mobile" or not family or payload.binding != binding:
        raise HTTPException(403, "mobile_binding_required")
    row = await db.scalar(
        select(Binding)
        .where(
            Binding.id == binding,
            Binding.organization_id == user.organization_id,
            Binding.user_id == user.id,
            Binding.state == "active",
            Binding.ended_at.is_(None),
            active_family(binding, family),
        )
        .with_for_update()
    )
    if row is None:
        raise HTTPException(403, "mobile_binding_required")
    previous = row.queue_report or {}
    if not previous.get("pending") and not payload.pending:
        return {"retry_id": None}
    if not previous.get("pending") and payload.pending:
        previous = {}
    now = utcnow()
    status = previous.get("state", "observed")
    if payload.retry_id and previous.get("retry_id") == str(payload.retry_id):
        status = "attempted"
    if not payload.pending:
        status = "empty"
    report = {
        **previous,
        "ticket": previous.get("ticket") or str(uuid4()),
        "pending": payload.pending,
        "oldest_at": (now - timedelta(seconds=payload.age_seconds)).isoformat()
        if payload.pending
        else None,
        "contact": now.isoformat(),
        "last_attempt_at": (
            (now - timedelta(seconds=payload.last_attempt_age_seconds)).isoformat()
            if payload.pending and payload.last_attempt_age_seconds is not None
            else None
        ),
        "error_category": payload.error_category
        if payload.pending and payload.last_attempt_age_seconds is not None
        else None,
        "state": status,
    }
    row.queue_report = report
    await db.commit()
    return {"retry_id": report.get("retry_id") if status == "requested" else None}


@router.post(ADMIN + "/health/{organization_id}/retry/{ticket}")
async def request_retry(
    organization_id: UUID, ticket: UUID, request: Request, ctx: Admin, db: Database
):
    from uuid import uuid4

    from app.models.entities import PersonalBinding as Binding
    from app.models.entities import utcnow

    await require_step_up(db, ctx, request)
    row = await db.scalar(
        select(Binding)
        .join(Organization, Organization.id == Binding.organization_id)
        .where(
            Organization.deleted_at.is_(None),
            Binding.organization_id == organization_id,
            admin_scope(ctx, Binding.organization_id),
            Binding.state == "active",
            Binding.ended_at.is_(None),
            Binding.queue_report["ticket"].as_string() == str(ticket),
        )
        .with_for_update(of=Binding)
    )
    if not row or not row.queue_report["pending"]:
        raise HTTPException(404, "queue_not_found")
    report = row.queue_report
    if report.get("state") != "requested":
        report = {
            **report,
            "state": "requested",
            "retry_id": str(uuid4()),
            "requested_at": utcnow().isoformat(),
        }
        row.queue_report = report
        await log_audit(
            db,
            ctx,
            request=request,
            action="mobile_queue.retry",
            resource_type="mobile_queue",
            resource_id=ticket,
            organization_id=organization_id,
            after={"retry_id": report["retry_id"]},
        )
        await db.commit()
    return {"retry_id": report["retry_id"], "state": "requested"}
