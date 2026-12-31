from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy import select

from app.api.v1.endpoints.placements import Context, Database
from app.core.device_sessions import eligible_users
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import DashboardSetting, Office, SiteDelegation, User, utcnow
from app.permissions.context import AUDITOR, HR_ADMIN, OFFICE_ADMIN
from app.permissions.dependencies import get_tenant_context
from app.services.audit_service import log_audit
from app.site_clients.service import SITE_READ_ROLES, _build_rows

router = APIRouter(prefix="/workspace", tags=["Dashboard"])


def reviewer(ctx):
    return ctx.is_super_admin or any(
        grant.name == HR_ADMIN
        and grant.organization_id == ctx.user.organization_id
        and grant.office_id is None
        for grant in ctx.grants
    )


def sites(ctx):
    query = select(Office).where(
        Office.organization_id == ctx.user.organization_id,
        Office.deleted_at.is_(None),
        Office.status == "active",
    )
    if ctx.is_client_viewer or not ctx.roles & SITE_READ_ROLES:
        return query.where(False)
    if OFFICE_ADMIN in ctx.roles:
        return query.where(
            Office.id.in_({g.office_id for g in ctx.grants if g.name == OFFICE_ADMIN})
        )
    if not reviewer(ctx) and not any(g.name == AUDITOR and g.office_id is None for g in ctx.grants):
        return query.where(Office.id.in_({g.office_id for g in ctx.grants if g.name == AUDITOR}))
    return query


class Options(BaseModel, extra="forbid"):
    version: int = Field(ge=0)
    office_id: UUID | None = None
    compact: bool = False
    home: str = Field(default="/dashboard", pattern=r"^/[a-z][a-z0-9/-]{0,79}$")
    favorites: list[Annotated[str, Field(pattern=r"^/[a-z][a-z0-9/-]{0,79}$")]] = Field(
        default_factory=list, max_length=12
    )
    contract: Literal["", "aktif", "perpanjangan", "tanpa_kontrak"] = ""
    hide_region: bool = False
    summary_first: bool = True
    tips: bool = True
    language: Literal["id"] = "id"


async def settings(ctx, db, changes=None):
    key = (ctx.user.id, ctx.user.organization_id)
    await db.scalar(select(User.id).where(User.id == key[0]).with_for_update())
    row = await db.get(DashboardSetting, key)
    current = Options(version=row.version, **row.options) if row else Options(version=0)
    allowed = (await db.scalars(sites(ctx).order_by(Office.name))).all()
    if changes and changes.version != current.version:
        raise ConflictError("Preferensi berubah. Muat ulang.")
    value = changes or current
    if value.office_id not in {o.id for o in allowed}:
        value.office_id = None
    options = value.model_dump(mode="json", exclude={"version"})
    if changes or (row and row.options != options):
        if not row:
            row = DashboardSetting(user_id=key[0], organization_id=key[1])
            db.add(row)
        value.version += 1
        row.version = value.version
        row.options = options
    result = {
        "options": value,
        "sites": [{"id": o.id, "name": o.name} for o in allowed],
        "can_send": reviewer(ctx) or OFFICE_ADMIN in ctx.roles,
    }
    await db.commit()
    return result


@router.get("")
async def read(ctx: Context, db: Database):
    return await settings(ctx, db)


@router.put("")
async def save(value: Options, ctx: Context, db: Database):
    return await settings(ctx, db, value)


class RequestGrant(BaseModel, extra="forbid", str_strip_whitespace=True):
    recipient: UUID
    office_id: UUID
    starts: AwareDatetime
    ends: AwareDatetime
    reason: str = Field(min_length=3, max_length=300)


def require(ok):
    if not ok:
        raise ForbiddenError("Pelimpahan tidak tersedia")


async def actor(db, org, uid):
    user = await db.scalar(eligible_users().where(User.organization_id == org, User.id == uid))
    require(user)
    result = await get_tenant_context(user, db)
    require(result.roles and not result.is_client_viewer)
    return result


async def validate(db, row):
    org = row.organization_id
    sender = await actor(db, org, row.sender)
    await actor(db, org, row.recipient)
    require(reviewer(sender) or OFFICE_ADMIN in sender.roles)
    site = await db.scalar(sites(sender).where(Office.id == row.office_id))
    require(site and row.sender != row.recipient and row.ends > utcnow())
    if row.reviewer:
        require(
            row.reviewer not in (row.sender, row.recipient)
            and reviewer(await actor(db, org, row.reviewer))
        )
    return site


async def record(db, ctx, row, event):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="site_summary." + event,
        resource_type="site_delegation",
        resource_id=row.id,
        organization_id=row.organization_id,
        after={
            k: str(getattr(row, k))
            for k in ("office_id", "sender", "recipient", "reviewer", "starts", "ends")
        },
    )
    await db.commit()


def visible(ctx):
    stmt = select(SiteDelegation).where(SiteDelegation.organization_id == ctx.user.organization_id)
    if not reviewer(ctx):
        stmt = stmt.where(
            (SiteDelegation.sender == ctx.user.id) | (SiteDelegation.recipient == ctx.user.id)
        )
    return stmt


@router.get("/grants")
async def grants(ctx: Context, db: Database):
    require(not ctx.is_client_viewer)
    rows = await db.scalars(
        visible(ctx)
        .where(~SiteDelegation.revoked, SiteDelegation.ends > utcnow())
        .order_by(SiteDelegation.ends)
    )
    return [
        {
            "id": r.id,
            "office_id": r.office_id,
            "reason": r.reason,
            "starts": r.starts,
            "ends": r.ends,
            "sender": r.sender,
            "recipient": r.recipient,
            "approved": bool(r.reviewer),
            "can_review": reviewer(ctx) and ctx.user.id not in (r.sender, r.recipient),
            "mine": r.recipient == ctx.user.id,
        }
        for r in rows
    ]


@router.post("/grants")
async def propose(value: RequestGrant, ctx: Context, db: Database):
    if value.starts >= value.ends:
        raise ValidationError("Periode tidak valid")
    row = SiteDelegation(
        **value.model_dump(), sender=ctx.user.id, organization_id=ctx.user.organization_id
    )
    await validate(db, row)
    db.add(row)
    await record(db, ctx, row, "requested")
    return {"id": row.id}


@router.post("/grants/{key}/{event}")
async def act(key: UUID, event: Literal["approve", "revoke", "read"], ctx: Context, db: Database):
    row = await db.scalar(visible(ctx).where(SiteDelegation.id == key).with_for_update())
    require(row and not row.revoked and not ctx.is_client_viewer)
    result = {}
    if event == "revoke":
        row.revoked = True
    elif event == "approve":
        require(not row.reviewer and reviewer(ctx))
        row.reviewer = ctx.user.id
        await validate(db, row)
    else:
        require(row.reviewer and ctx.user.id == row.recipient and row.starts <= utcnow())
        site = await validate(db, row)
        data = (await _build_rows(db, [site]))[0]
        require(row.ends > utcnow())
        result = {k: data[k] for k in ("site_name", "present_today", "personnel_count")}
    await record(db, ctx, row, event)
    return result
