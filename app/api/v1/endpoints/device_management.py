from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.device_sessions import linked_employee, valid_session
from app.core.rate_limit import enforce_rate_limit
from app.models.entities import (
    ApkRiskEvent, AuditLog, DeviceNotice, DeviceReplacement as Replacement, Employee, InstallationKey,
    Organization, PersonalBinding as Binding, RefreshToken, User,
)
from app.permissions.context import HR_ADMIN, SUPERVISOR, TenantContext
from app.permissions.dependencies import get_tenant_context, require_org_admin
from app.schemas.device_proofs import Challenge, Installation, ReplacementStatus
from app.services import device_replacements as policy
from app.services.device_proofs import prove
from app.services.personal_bindings import lock_owner, restrict_binding

router = APIRouter(tags=["Device management"])


class Reason(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    reason: str = Field(min_length=3, max_length=500)


class Decision(Reason):
    approve: bool


def admin_scope(ctx, column):
    if ctx.is_super_admin:
        return True
    return column.in_({g.organization_id or ctx.organization_id for g in ctx.grants
                       if g.name == HR_ADMIN and g.office_id is None})


async def fresh_mfa(db, ctx, request):
    audience, family, binding = request.state.session_scope
    now = datetime.now(timezone.utc)
    if audience and await valid_session(db, ctx.user, audience, family, binding):
        methods = ["webauthn"] if ctx.is_super_admin else ["webauthn", "password_installation"]
        if await db.scalar(select(RefreshToken.id).where(
            RefreshToken.user_id == ctx.user.id, RefreshToken.family_id == family,
            RefreshToken.audience == audience, RefreshToken.revoked_at.is_(None),
            RefreshToken.expires_at > now, RefreshToken.mfa_method.in_(methods),
            RefreshToken.mfa_at.between(now - timedelta(minutes=5), now),
        )):
            return True
    return False


async def require_step_up(db, ctx, request):
    if not await fresh_mfa(db, ctx, request):
        raise HTTPException(403, "fresh_mfa_required")


@router.get("/devices/me")
async def mine(ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    binding = await db.scalar(select(Binding).where(
        Binding.user_id == ctx.user.id, Binding.organization_id == ctx.organization_id,
        Binding.employee_id == ctx.employee_id, Binding.ended_at.is_(None)))
    pending = await db.scalars(select(Replacement).where(
        *policy.live(ctx.user), Replacement.employee_id == ctx.employee_id,
    ).order_by(Replacement.created_at.desc()))
    return {"state": binding.state if binding else None,
            "requests": [ReplacementStatus(request_id=r.id, kind=r.kind, state=r.state,
                                            expires_at=r.expires_at) for r in pending]}


@router.post("/devices/registrations/{request_id}/transfer")
async def approve_transfer(request_id: UUID, payload: Installation, request: Request,
                           ctx: TenantContext = Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    policy.require_replacements()
    await enforce_rate_limit(f"ratelimit:transfer:{ctx.user.id}", 10, 60, fail_closed=True)
    owner = await lock_owner(db, ctx.user)
    audience, family, binding = request.state.session_scope
    if audience != "mobile" or not await valid_session(db, owner, audience, family, binding):
        raise HTTPException(403, "old_device_required")
    item = await db.scalar(select(Replacement).where(
        *policy.live(owner), Replacement.id == request_id, Replacement.kind == "transfer",
        Replacement.employee_id == ctx.employee_id, Replacement.prior_id == binding,
        Replacement.state == "pending",
    ).with_for_update())
    if not item:
        raise HTTPException(404, "request_unavailable")
    result = await prove(db, owner, payload, transfer=item)
    if isinstance(result, Challenge):
        return result
    await policy.decide(db, owner, item, owner.id, True, "Signed by active installation")
    return {"state": "approved"}


@router.post("/devices/me/lost")
async def lost(payload: Reason, request: Request, ctx: TenantContext = Depends(get_tenant_context),
               db: AsyncSession = Depends(get_db)):
    owner = await lock_owner(db, ctx.user)
    audience, family, binding = request.state.session_scope
    if audience != "mobile" or not await valid_session(db, owner, audience, family, binding):
        raise HTTPException(403, "verification_required")
    await restrict_binding(db, user=owner, binding_id=binding, actor_id=owner.id,
                           state="suspended", reason=payload.reason)
    await db.commit()
    return {"state": "suspended"}


async def admin_target(db, ctx, model, resource_id):
    owner = await db.scalar(select(User).join(model, model.user_id == User.id).where(
        model.id == resource_id, model.organization_id == User.organization_id,
        admin_scope(ctx, model.organization_id),
    ).with_for_update(of=User))
    if not owner:
        raise HTTPException(404, "device_unavailable")
    item = await db.scalar(select(model).where(model.id == resource_id,
        model.organization_id == owner.organization_id, model.user_id == owner.id).with_for_update())
    if not item:
        raise HTTPException(404, "device_unavailable")
    return owner, item


@router.post("/admin/device-requests/{request_id}/decision")
async def decision(request_id: UUID, payload: Decision, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: AsyncSession = Depends(get_db)):
    policy.require_replacements()
    owner, item = await admin_target(db, ctx, Replacement, request_id)
    if owner.id == ctx.user.id or item.kind != "recovery":
        raise HTTPException(403, "independent_recovery_only")
    if not await db.scalar(select(Employee.id).where(*linked_employee(owner), Employee.id == item.employee_id)):
        raise HTTPException(409, "employee_changed")
    await require_step_up(db, ctx, request)
    await policy.decide(db, owner, item, ctx.user.id, payload.approve, payload.reason)
    return {"state": item.state}


@router.post("/admin/devices/{binding_id}/{action}")
async def restrict(binding_id: UUID, action: Literal["suspend", "revoke"], payload: Reason, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: AsyncSession = Depends(get_db)):
    owner, _ = await admin_target(db, ctx, Binding, binding_id)
    if action == "revoke":
        await require_step_up(db, ctx, request)
    state = "suspended" if action == "suspend" else "revoked"
    await restrict_binding(db, user=owner, binding_id=binding_id, actor_id=ctx.user.id,
                           state=state, reason=payload.reason)
    await db.commit()
    return {"state": state}


@router.get("/admin/devices")
async def directory(request: Request, view: Literal["active", "pending", "suspended", "shared", "alerts", "history", "notices", "apk"] = "pending",
                    cursor: UUID | None = None, ctx: TenantContext = Depends(get_tenant_context),
                    db: AsyncSession = Depends(get_db)):
    manager = ctx.is_super_admin or HR_ADMIN in ctx.roles
    if not manager and (SUPERVISOR not in ctx.roles or view not in {"active", "suspended"}):
        raise HTTPException(403, "device_scope_required")
    if view == "shared":
        return {"items": [], "next_cursor": None, "enabled": False}
    if view == "apk":
        model = ApkRiskEvent
        query = select(model.id, Organization.name.label("organization"), User.full_name.label("name"),
                       model.created_at.label("date"), model.verdict.label("state"),
                       model.reasons, model.operation, model.blocked).join(
            User, and_(model.user_id == User.id, model.organization_id == User.organization_id)
        ).join(Organization, Organization.id == model.organization_id).where(
            admin_scope(ctx, model.organization_id),
            model.created_at > datetime.now(timezone.utc) - timedelta(days=30))
    elif view == "notices":
        model = DeviceNotice
        query = select(DeviceNotice.id, Organization.name.label("organization"), User.full_name.label("name"),
                       DeviceNotice.created_at.label("date"), DeviceNotice.action.label("state"),
                       DeviceNotice.attempts, DeviceNotice.delivered_at).join(
            User, and_(DeviceNotice.user_id == User.id, DeviceNotice.organization_id == User.organization_id)
        ).join(Organization, Organization.id == DeviceNotice.organization_id).where(
            admin_scope(ctx, DeviceNotice.organization_id))
    elif view == "alerts":
        query = select(AuditLog.id, Organization.name.label("organization"), User.full_name.label("name"),
                       AuditLog.created_at.label("date"), AuditLog.action.label("state")).join(
            User, and_(AuditLog.actor_id == User.id, AuditLog.organization_id == User.organization_id)
        ).join(Organization, Organization.id == AuditLog.organization_id).where(
            admin_scope(ctx, AuditLog.organization_id), AuditLog.action == "device.invalid_signature")
        model = AuditLog
    else:
        model = Replacement if view == "pending" else Binding
        query = select(model.id, Employee.full_name.label("name"), Organization.name.label("organization"),
                       model.state).join(Employee, and_(Employee.id == model.employee_id,
                       Employee.organization_id == model.organization_id)).join(
            Organization, Organization.id == model.organization_id)
        if manager:
            query = query.where(admin_scope(ctx, model.organization_id))
        else:
            query = query.where(
                model.organization_id == ctx.organization_id, Employee.deleted_at.is_(None),
                Employee.manager_id == ctx.employee_id if ctx.employee_id else False,
            )
        if view == "pending":
            query = query.add_columns(Replacement.created_at.label("date"), Replacement.kind,
                Replacement.expires_at, (Replacement.user_id != ctx.user.id).label("independent")).where(
                Replacement.state.in_(("pending", "approved")), Replacement.expires_at > datetime.now(timezone.utc))
        else:
            query = query.add_columns(Binding.activated_at.label("date"), Binding.ended_at, Binding.suspended_at)
            if manager:
                query = query.join(InstallationKey, InstallationKey.id == Binding.key_id).add_columns(
                    InstallationKey.model, InstallationKey.os_version, InstallationKey.app_version,
                    InstallationKey.last_seen_at)
            query = query.where(Binding.ended_at.is_not(None) if view == "history" else Binding.state == view)
    if view == "apk":
        if cursor:
            previous = await db.scalar(select(model.created_at).where(
                model.id == cursor, admin_scope(ctx, model.organization_id)))
            if not previous:
                raise HTTPException(404, "cursor_unavailable")
            query = query.where(tuple_(model.created_at, model.id) < (previous, cursor))
        query = query.order_by(model.created_at.desc())
    elif cursor:
        query = query.where(model.id < cursor)
    rows = (await db.execute(query.order_by(model.id.desc()).limit(26))).mappings().all()
    return {
        "items": [dict(row) for row in rows[:25]],
        "next_cursor": rows[24].id if len(rows) > 25 else None,
        "fresh_mfa": manager and await fresh_mfa(db, ctx, request),
    }
