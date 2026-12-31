"""Request, independently review, then repeat the exact authorized operation."""
from datetime import datetime, timedelta, timezone
import hmac
import json

from fastapi import HTTPException
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.device_sessions import eligible_users
from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import CriticalApproval as Approval, Role, User, UserRole
from app.services.audit_service import log_audit

PRIVILEGED = {"super_admin", "hr_admin", "office_admin", "bujp_admin"}


def enforced():
    settings = get_settings()
    env = settings.app_env.strip().lower()
    return env != "test" and (env != "development" or settings.web_mfa_enabled)


def digest(value):
    data = json.dumps(value, default=str, sort_keys=True, separators=(",", ":")).encode()
    return hmac.digest(get_settings().secret_key.encode(), data, "sha256").hex()


async def grants(db, uid):
    return (await db.execute(select(UserRole.id, Role.name, UserRole.organization_id, UserRole.office_id)
                             .join(Role, Role.id == UserRole.role_id).where(UserRole.user_id == uid)
                             .order_by(UserRole.id))).all()


async def reviewer_version(db, uid, org, global_only):
    user = await db.scalar(eligible_users().where(User.id == uid)
                           .execution_options(populate_existing=True))
    if not user:
        return None
    roles = await grants(db, uid)
    if not any((name == "super_admin" and tenant in (None, user.organization_id)) or
               (not global_only and name == "hr_admin" and tenant == user.organization_id == org and not office)
               for _, name, tenant, office in roles):
        return None
    return digest([user.token_version, [tuple(r) for r in roles]])


async def audit(db, row, actor):
    await log_audit(db, None, organization_id=row.organization_id, actor_id=actor,
                    action="security.review_" + row.state, resource_type="critical_approval",
                    resource_id=row.id, after={"operation": row.action})


async def require_review(db, ctx, action, target, version, summary, *, org=None, global_only=False, consume=True):
    if not enforced():
        return
    org = org or ctx.organization_id
    actor = ctx.user.id
    target = str(target)
    key = [org, actor, action, target]
    fingerprint = digest([key, version, summary, global_only, ctx.user.token_version,
                          [tuple(g) for g in await grants(db, actor)]])
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": digest(key)})
    now = datetime.now(timezone.utc)
    row = await db.scalar(select(Approval).where(
        Approval.organization_id == org, Approval.requester == actor, Approval.action == action,
        Approval.target == target, Approval.state.in_(("pending", "approved"))).with_for_update())
    if row:
        if row.fingerprint == fingerprint and row.expires_at > now:
            if row.state == "pending":
                raise ConflictError("Menunggu persetujuan independen di Pusat keamanan.")
            if row.reviewer and row.reviewer != actor and row.reviewer_version == await reviewer_version(
                    db, row.reviewer, org, global_only):
                if not consume:
                    return
                row.state = "consumed"
                await audit(db, row, actor)
                await db.flush()
                return
        row.state = "invalidated"
        await audit(db, row, actor)
        await db.flush()
    row = Approval(organization_id=org, requester=actor, action=action, target=target, summary=summary,
                   fingerprint=fingerprint, global_only=global_only, state="pending",
                   expires_at=now + timedelta(minutes=15))
    db.add(row)
    await db.flush()
    await audit(db, row, actor)
    await db.commit()
    raise ConflictError("Permintaan dikirim ke Pusat keamanan. Setelah disetujui, ulangi tindakan yang sama.")


async def account_review(db, ctx, user, action, change, *, proposed=(), description=None, global_only=False):
    if not enforced():
        return
    existing = await grants(db, user.id)
    names = {r.name for r in existing} | set(proposed)
    if names & PRIVILEGED:
        await require_review(db, ctx, action, user.id,
                             [user.token_version, [tuple(g) for g in existing], change],
                             description or ", ".join(sorted(names & PRIVILEGED)) + " · " + action,
                             org=user.organization_id, global_only=global_only or "super_admin" in names or any(
                                 r.organization_id not in (None, user.organization_id) for r in existing))


async def decide(db, ctx, current, key, approve):
    now = datetime.now(timezone.utc)
    if not current.mfa_at or not timedelta() <= now - current.mfa_at <= timedelta(minutes=5):
        raise ForbiddenError("Verifikasi ulang diperlukan.")
    row = await db.scalar(select(Approval).where(Approval.id == key).with_for_update())
    uid = ctx.user.id
    if not row or not (version := await reviewer_version(db, uid, row.organization_id, row.global_only)):
        raise HTTPException(404, "Permintaan tidak tersedia")
    if uid == row.requester or str(uid) == row.target:
        raise ForbiddenError("Pemeriksa harus berbeda dari pengaju dan akun tujuan.")
    if row.state != "pending" or row.expires_at <= now:
        raise ConflictError("Permintaan tidak berlaku.")
    row.reviewer, row.reviewer_version = uid, version
    row.state = "approved" if approve else "rejected"
    await audit(db, row, uid)
    await db.commit()


async def role_review(db, ctx, user, roles, reason=None):
    change = [(r.name, org, site) for r, org, site in roles]
    summary = "Peran baru · " + ", ".join(f"{name} ({org or 'global'}, {site or 'semua lokasi'})"
                                           for name, org, site in change)
    await account_review(db, ctx, user, "Ganti peran", [change, reason], proposed=[r.name for r, _, _ in roles],
                         description=summary, global_only=any(org not in (None, user.organization_id)
                                                              for _, org, _ in change))


async def creation_review(db, ctx, org, payload, roles):
    names = {r.name for r, _, _ in roles}
    if names & PRIVILEGED:
        await require_review(db, ctx, "Buat administrator", digest(str(payload.email).lower()),
                             payload.model_dump(mode="json"), ", ".join(sorted(names)),
                             org=org, global_only="super_admin" in names or any(
                                 tenant not in (None, org) for _, tenant, _ in roles))
