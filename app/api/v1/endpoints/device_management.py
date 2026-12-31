from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import and_, func, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.device_sessions import enrollment_open, linked_employee, valid_session
from app.core.rate_limit import enforce_rate_limit
from app.models.entities import (
    ApkRiskEvent, AuditLog, DeviceNotice, DeviceReplacement as Replacement, Employee, InstallationKey,
    AttendanceSession, BiometricVerificationAttempt, EmployeeOffice, Office, OfflineGrant,
    Organization, PersonalBinding as Binding, RefreshToken, Role, User, UserRole,
)
from app.permissions.context import HR_ADMIN, SUPER_ADMIN, SUPERVISOR, TenantContext
from app.services.audit_service import log_audit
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
        methods = ["webauthn"] if ctx.is_super_admin else ["webauthn", "totp", "password_installation"]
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


def visible_owner(ctx, model):
    if ctx.is_super_admin:
        return True
    return ~select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
        UserRole.user_id == model.user_id, Role.name == SUPER_ADMIN,
    ).exists()


def supervisor_scope(ctx):
    sites = {g.office_id for g in ctx.grants if g.name == SUPERVISOR and g.office_id} or ctx.employee_office_ids
    return and_(
        Binding.organization_id == ctx.organization_id, Binding.user_id != ctx.user.id,
        Binding.ended_at.is_(None), Employee.deleted_at.is_(None),
        Employee.manager_id == ctx.employee_id if ctx.employee_id else False,
        select(EmployeeOffice.employee_id).where(
            EmployeeOffice.employee_id == Employee.id,
            EmployeeOffice.organization_id == ctx.organization_id,
            EmployeeOffice.office_id.in_(sites), EmployeeOffice.is_primary.is_(True),
        ).exists() if sites else True,
    )


REFERRAL = "device.recovery_referred"


def referral_filter(binding_id, org_id):
    return and_(AuditLog.organization_id == org_id, AuditLog.resource_type == "personal_binding",
                AuditLog.resource_id == binding_id, AuditLog.action == REFERRAL)


@router.post("/admin/device-referrals/{binding_id}", status_code=201)
async def refer(binding_id: UUID, payload: Reason, ctx: TenantContext = Depends(get_tenant_context),
                db: AsyncSession = Depends(get_db)):
    ctx.assert_read_only()
    if SUPERVISOR not in ctx.roles:
        raise HTTPException(403, "supervisor_required")
    binding = await db.scalar(select(Binding).join(Employee, and_(
        Employee.id == Binding.employee_id, Employee.organization_id == Binding.organization_id,
    )).where(Binding.id == binding_id, visible_owner(ctx, Binding), supervisor_scope(ctx))
        .with_for_update(of=Binding))
    if not binding:
        raise HTTPException(404, "device_unavailable")
    if await db.scalar(select(AuditLog.id).where(referral_filter(binding.id, ctx.organization_id))):
        raise HTTPException(409, "already_referred")
    await log_audit(db, ctx, action=REFERRAL, resource_type="personal_binding",
                    resource_id=binding.id, after={"reason": payload.reason})
    await db.commit()
    return {"state": "referred"}


async def admin_target(db, ctx, model, resource_id):
    owner = await db.scalar(select(User).join(model, model.user_id == User.id).where(
        model.id == resource_id, model.organization_id == User.organization_id,
        admin_scope(ctx, model.organization_id), visible_owner(ctx, model),
    ).with_for_update(of=User))
    if not owner:
        raise HTTPException(404, "device_unavailable")
    item = await db.scalar(select(model).where(model.id == resource_id,
        model.organization_id == owner.organization_id, model.user_id == owner.id).with_for_update())
    if not item:
        raise HTTPException(404, "device_unavailable")
    return owner, item


def identity_proof(item):
    attempt = BiometricVerificationAttempt
    return select(attempt.id).where(
        attempt.id == item.verification_id, attempt.organization_id == item.organization_id,
        attempt.employee_id == item.employee_id, attempt.verification_status == "verified",
        attempt.liveness_status == "accepted",
    )


def reported_by(actor, item):
    return select(AuditLog.id).where(
        referral_filter(item.prior_id, item.organization_id), AuditLog.actor_id == actor,
    )


@router.post("/admin/device-requests/{request_id}/decision")
async def decision(request_id: UUID, payload: Decision, request: Request,
                   ctx: TenantContext = Depends(require_org_admin), db: AsyncSession = Depends(get_db)):
    policy.require_replacements()
    owner, item = await admin_target(db, ctx, Replacement, request_id)
    if payload.approve and not await enrollment_open(db, owner):
        raise HTTPException(403, "replacement_disabled")
    if owner.id == ctx.user.id or item.kind != "recovery":
        raise HTTPException(403, "independent_recovery_only")
    if not await db.scalar(select(Employee.id).where(*linked_employee(owner), Employee.id == item.employee_id)):
        raise HTTPException(409, "employee_changed")
    await require_step_up(db, ctx, request)
    # Serialize the independence check with a simultaneous supervisor referral.
    await db.scalar(select(Binding.id).where(
        Binding.id == item.prior_id, Binding.user_id == owner.id,
        Binding.organization_id == owner.organization_id,
    ).with_for_update())
    if await db.scalar(reported_by(ctx.user.id, item)):
        raise HTTPException(403, "independent_recovery_only")
    if payload.approve and not await db.scalar(identity_proof(item)):
        raise HTTPException(409, "identity_evidence_required")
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
async def directory(request: Request, view: Literal["active", "pending", "suspended", "shared", "alerts", "history", "notices", "apk", "decisions", "referrals"] = "pending",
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
        model = Replacement if view in {"pending", "decisions"} else Binding
        query = select(model.id, Employee.full_name.label("name"), Organization.name.label("organization"),
                       model.state).join(Employee, and_(Employee.id == model.employee_id,
                       Employee.organization_id == model.organization_id)).join(
            Organization, Organization.id == model.organization_id)
        query = query.where(visible_owner(ctx, model))
        if manager:
            query = query.where(admin_scope(ctx, model.organization_id))
        else:
            query = query.where(supervisor_scope(ctx))
        primary = select(Office.name).join(EmployeeOffice, and_(
            EmployeeOffice.office_id == Office.id, EmployeeOffice.organization_id == Office.organization_id,
        )).where(EmployeeOffice.organization_id == model.organization_id,
                 EmployeeOffice.employee_id == model.employee_id, EmployeeOffice.is_primary.is_(True)
        ).order_by(Office.id).limit(1).scalar_subquery()
        query = query.add_columns(primary.label("office"))
        if model is Replacement:
            verified = identity_proof(Replacement).exists()
            independent = and_(Replacement.user_id != ctx.user.id, ~reported_by(ctx.user.id, Replacement).exists())
            query = query.add_columns(Replacement.created_at.label("date"), Replacement.kind,
                Replacement.expires_at, Replacement.reason, verified.label("identity_verified"),
                independent.label("independent"))
            if view == "pending":
                query = query.where(Replacement.state.in_(("pending", "approved")),
                                    Replacement.expires_at > datetime.now(timezone.utc))
            else:
                query = query.where(Replacement.decided_by.is_not(None))
        else:
            referral = select(AuditLog.after_data["reason"].as_string()).where(
                referral_filter(Binding.id, Binding.organization_id)).limit(1).scalar_subquery()
            query = query.add_columns(Binding.activated_at.label("date"), Binding.ended_at, Binding.suspended_at,
                                      referral.is_not(None).label("referred"))
            if manager:
                sync = select(func.max(OfflineGrant.consumed_at)).join(
                    AttendanceSession, AttendanceSession.id == OfflineGrant.session_id
                ).where(OfflineGrant.binding_id == Binding.id,
                        AttendanceSession.employee_id == Binding.employee_id,
                        AttendanceSession.organization_id == Binding.organization_id).scalar_subquery()
                risk = select(ApkRiskEvent.verdict).where(
                    ApkRiskEvent.organization_id == Binding.organization_id,
                    ApkRiskEvent.user_id == Binding.user_id,
                    ApkRiskEvent.created_at >= datetime.now(timezone.utc) - timedelta(days=30),
                ).order_by(ApkRiskEvent.created_at.desc(), ApkRiskEvent.id.desc()).limit(1).scalar_subquery()
                query = query.join(InstallationKey, and_(
                    InstallationKey.id == Binding.key_id, InstallationKey.organization_id == Binding.organization_id,
                )).add_columns(InstallationKey.model, InstallationKey.os_version, InstallationKey.app_version,
                    InstallationKey.last_seen_at, Binding.reason, sync.label("last_sync_at"),
                    risk.label("account_apk_risk"), referral.label("referral_reason"))
            if view == "referrals":
                query = query.where(referral.is_not(None), Binding.ended_at.is_(None))
            else:
                query = query.where(Binding.ended_at.is_not(None) if view == "history" else Binding.state == view)
    if view in {"apk", "notices", "alerts"}:
        query = query.where(~select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
            UserRole.user_id == User.id, Role.name == SUPER_ADMIN,
        ).exists()) if not ctx.is_super_admin else query
    if view == "apk":
        if cursor:
            previous = await db.scalar(select(model.created_at).where(
                model.id == cursor, admin_scope(ctx, model.organization_id), visible_owner(ctx, model)))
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
