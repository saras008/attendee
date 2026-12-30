"""Replacement policy. All writers lock the owner before reading current state."""
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select, update

from app.core.config import get_settings
from app.models.entities import DeviceReplacement as Replacement, PersonalBinding, InstallationKey
from app.schemas.device_proofs import ReplacementStatus
from app.services.audit_service import log_audit
from app.services.personal_bindings import restrict_binding


def require_replacements():
    settings = get_settings()
    if (not settings.device_proofs_enabled or not settings.device_replacement_enabled
            or settings.app_env.strip().lower() in {"prod", "production"}):
        raise HTTPException(403, "replacement_disabled")


async def current(db, user, employee_id):
    prior = await db.scalar(select(PersonalBinding).where(
        PersonalBinding.user_id == user.id, PersonalBinding.organization_id == user.organization_id,
    ).order_by(PersonalBinding.activated_at.desc()).limit(1).with_for_update())
    if not prior or prior.employee_id != employee_id or prior.state == "replaced":
        raise HTTPException(409, "binding_changed")
    return prior


def live(user):
    return (
        Replacement.organization_id == user.organization_id, Replacement.user_id == user.id,
        Replacement.token_version == user.token_version,
        Replacement.state.in_(("pending", "approved")),
        Replacement.expires_at > datetime.now(timezone.utc),
    )


async def candidate(db, user, prior, fingerprint, reference):
    return await db.scalar(select(Replacement).where(
        *live(user), Replacement.prior_id == prior.id, Replacement.prior_state == prior.state,
        Replacement.employee_id == prior.employee_id, Replacement.fingerprint == fingerprint,
        Replacement.installation_hash == reference,
    ).with_for_update())


async def status(db, user, employee_id, fingerprint, reference):
    item = await db.scalar(select(Replacement).where(
        Replacement.organization_id == user.organization_id, Replacement.user_id == user.id,
        Replacement.employee_id == employee_id, Replacement.token_version == user.token_version,
        Replacement.fingerprint == fingerprint, Replacement.installation_hash == reference,
    ).order_by(Replacement.created_at.desc()).limit(1))
    if not item:
        raise HTTPException(404, "request_unavailable")
    state = item.state
    if state in ("pending", "approved") and item.expires_at <= datetime.now(timezone.utc):
        state = "expired"
    await db.commit()
    return ReplacementStatus(request_id=item.id, kind=item.kind, state=state, expires_at=item.expires_at)


async def audit(db, item, actor):
    await db.flush()
    await log_audit(db, None, action=f"device.{item.kind}.{item.state}", resource_type="device_replacement",
                    resource_id=item.id, actor_id=actor, organization_id=item.organization_id,
                    after={"reason": item.reason} if item.reason else None)


async def submit(db, user, prior, intent, fingerprint, reference, verification_id):
    now = datetime.now(timezone.utc)
    if intent == "lost" and prior.state == "active":
        await restrict_binding(db, user=user, binding_id=prior.id, actor_id=user.id,
                               state="suspended", reason="Verified loss report")
    if await db.scalar(select(InstallationKey.id).where(
        InstallationKey.organization_id == user.organization_id,
        (InstallationKey.fingerprint == fingerprint) | (InstallationKey.installation_hash == reference),
    )):
        if intent == "lost":
            await db.commit()
        raise HTTPException(409, "installation_unavailable")
    repeated = await db.scalar(select(Replacement.id).where(
        Replacement.organization_id == user.organization_id, Replacement.user_id == user.id,
        (Replacement.created_at >= now - timedelta(days=30)) |
        (Replacement.redeemed_at >= now - timedelta(days=30)),
    ).limit(1))
    kind = "transfer" if intent == "transfer" and prior.state == "active" and not repeated else "recovery"
    await db.execute(update(Replacement).where(*live(user)).values(state="cancelled"))
    item = Replacement(organization_id=user.organization_id, employee_id=prior.employee_id,
                       user_id=user.id, prior_id=prior.id, prior_state=prior.state,
                       token_version=user.token_version, fingerprint=fingerprint, installation_hash=reference,
                       verification_id=verification_id, kind=kind, state="pending",
                       expires_at=now + timedelta(hours=24))
    db.add(item)
    await audit(db, item, user.id)
    await db.commit()
    return ReplacementStatus(request_id=item.id, kind=kind, state=item.state, expires_at=item.expires_at)


async def decide(db, user, item, actor, approve, reason):
    prior = await current(db, user, item.employee_id)
    now = datetime.now(timezone.utc)
    if (item.state != "pending" or item.expires_at <= now or item.token_version != user.token_version
            or item.prior_id != prior.id or item.prior_state != prior.state or not user.is_active):
        raise HTTPException(409, "request_changed")
    if item.kind == "recovery" and actor == user.id:
        raise HTTPException(403, "self_approval_forbidden")
    item.state = "approved" if approve else "denied"
    item.decided_by, item.reason = actor, reason
    if approve:
        item.expires_at = min(item.expires_at, now + timedelta(minutes=10))
    await audit(db, item, actor)
    await db.commit()
