from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.device_sessions import web_activity_valid
from app.permissions.dependencies import get_tenant_context
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.models.entities import RefreshToken, User, WebBrowser, WebChallenge
from app.services.web_factors import export_scope
from app.services.audit_service import log_audit
from app.services.personal_bindings import lock_owner
from app.services.web_security import WebInput, ceremony

router = APIRouter(prefix="/auth/web", tags=["Web security"])


class Trust(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    label: str = Field(min_length=1, max_length=64)


async def session(request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    audience, family, _ = request.state.session_scope
    if audience != "web":
        raise HTTPException(403, "web_session_required")
    version = user.token_version
    user = await lock_owner(db, user)
    current = await db.scalar(select(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.family_id == family,
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > datetime.now(timezone.utc),
        web_activity_valid(datetime.now(timezone.utc)),
        RefreshToken.audience == "web", RefreshToken.browser_id.is_not(None),
        RefreshToken.mfa_method.in_(("webauthn", "totp")),
    ).with_for_update())
    if not current or not user.is_active or version != user.token_version:
        raise HTTPException(403, "passkey_session_required")
    return user, current


@router.post("/step-up")
async def step_up(payload: WebInput, pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, current = pair
    await enforce_rate_limit(f"ratelimit:web-step-up:{user.id}", 10, 60, fail_closed=True)
    if current.monitor_only and payload.export_request:
        raise HTTPException(403, "monitor_only")
    prompt = await ceremony(db, user, payload, family=current.family_id,
                            purpose=f"monitor_exit:{current.web_activity_at.isoformat()}" if current.monitor_only else "")
    if prompt:
        return prompt
    current.mfa_at = datetime.now(timezone.utc)
    current.monitor_only = False
    current.web_activity_at = current.mfa_at
    if payload.export_request:
        db.add(WebChallenge(user_id=user.id, organization_id=user.organization_id,
                            scope=export_scope(current.family_id), state={},
                            expires_at=current.mfa_at + timedelta(minutes=1)))
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.step_up", resource_type="web_browser", resource_id=current.browser_id)
    await db.commit()
    return {"verified": True}


@router.get("/sessions")
async def sessions(pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, current = pair
    now = datetime.now(timezone.utc)
    browsers = await db.scalars(select(WebBrowser).where(
        WebBrowser.user_id == user.id, WebBrowser.organization_id == user.organization_id,
    ).order_by(WebBrowser.last_login.desc()))
    active = (await db.scalars(select(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.audience == "web",
        RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now, web_activity_valid(now),
    ))).all()
    return [{"id": b.id, "label": b.label, "trusted_until": b.trusted_until, "last_login": b.last_login,
             "current": b.id == current.browser_id,
             "sessions": [{"id": t.family_id, "current": t.family_id == current.family_id,
                           "expires_at": t.expires_at} for t in active if t.browser_id == b.id]}
            for b in browsers if (b.trusted_until and b.trusted_until > now)
            or any(t.browser_id == b.id for t in active)]


@router.post("/trust")
async def trust(payload: Trust, pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, current = pair
    now = datetime.now(timezone.utc)
    if not current.mfa_at or not timedelta() <= now - current.mfa_at <= timedelta(minutes=5):
        raise HTTPException(403, "fresh_mfa_required")
    await db.execute(update(WebBrowser).where(
        WebBrowser.user_id == user.id, WebBrowser.organization_id == user.organization_id,
        WebBrowser.id == current.browser_id,
    ).values(label=payload.label, trusted_until=now + timedelta(days=30)))
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.trusted", resource_type="web_browser", resource_id=current.browser_id)
    await db.commit()
    return {"trusted": True}


@router.delete("/sessions/{family}", status_code=204)
async def revoke_session(family: UUID, pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, _ = pair
    changed = await db.execute(update(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.audience == "web",
        RefreshToken.family_id == family, RefreshToken.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(timezone.utc)))
    if not changed.rowcount:
        raise HTTPException(404, "session_unavailable")
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.session_revoked", resource_type="web_session", resource_id=family)
    await db.commit()


@router.delete("/browsers/{browser_id}", status_code=204)
async def forget(browser_id: UUID, pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, _ = pair
    changed = await db.execute(update(WebBrowser).where(
        WebBrowser.user_id == user.id, WebBrowser.organization_id == user.organization_id,
        WebBrowser.id == browser_id,
    ).values(label=None, trusted_until=None))
    if not changed.rowcount:
        raise HTTPException(404, "browser_unavailable")
    await db.execute(update(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.browser_id == browser_id,
        RefreshToken.audience == "web", RefreshToken.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(timezone.utc)))
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.browser_removed", resource_type="web_browser", resource_id=browser_id)
    await db.commit()


@router.post("/activity", status_code=204)
async def activity(pair=Depends(session), db: AsyncSession = Depends(get_db)):
    _, current = pair
    if current.monitor_only:
        raise HTTPException(403, "monitor_only")
    current.web_activity_at = datetime.now(timezone.utc)
    await db.commit()


@router.post("/monitor", status_code=204)
async def enter_monitor(pair=Depends(session), ctx=Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    user, current = pair
    if not ctx.can_read_dashboard:
        raise HTTPException(403, "dashboard_required")
    current.monitor_only = True
    current.web_activity_at = datetime.now(timezone.utc)
    current.mfa_at = None
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.monitor_started", resource_type="web_session", resource_id=current.family_id)
    await db.commit()


@router.get("/monitor")
async def monitor(ctx=Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    from app.phase6.dashboard_summary import summary

    data = await summary(db, ctx, office_id=None, days=7, section="live")
    return {"generated_at": data["generated_at"], **{
        key: data["kpis"][key] for key in ("hadir_tercatat", "belum_check_in", "kekurangan_personel")
    }}


@router.post("/logout-all", status_code=204)
async def logout_all(pair=Depends(session), db: AsyncSession = Depends(get_db)):
    user, current = pair
    if current.monitor_only:
        raise HTTPException(403, "monitor_only")
    user.token_version += 1
    await db.execute(update(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None),
    ).values(revoked_at=datetime.now(timezone.utc)))
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.logout_all", resource_type="user", resource_id=user.id)
    await db.commit()


@router.get("/security-center")
async def center(organization: bool = False, pair=Depends(session), ctx=Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    from app.services.security_center import security_center

    return await security_center(db, ctx, pair[1], organization)


@router.get("/reviews")
async def reviews(pair=Depends(session), ctx=Depends(get_tenant_context), db: AsyncSession = Depends(get_db)):
    from app.models.entities import CriticalApproval as Approval
    from app.services.independent_review import reviewer_version

    uid = ctx.user.id
    query = select(Approval).where(Approval.expires_at > datetime.now(timezone.utc),
                                   Approval.state.in_(("pending", "approved", "rejected")))
    global_admin = await reviewer_version(db, uid, ctx.organization_id, True)
    local_admin = await reviewer_version(db, uid, ctx.organization_id, False)
    if not global_admin:
        visible = Approval.requester == uid
        if local_admin:
            visible |= (Approval.organization_id == ctx.organization_id) & ~Approval.global_only
        query = query.where(visible)
    rows = await db.scalars(query.order_by(Approval.expires_at.desc()).limit(50))
    return [dict(id=row.id, action=row.action, summary=row.summary, target=row.target,
                 organization_id=row.organization_id, requester=row.requester, expires_at=row.expires_at,
                 state=row.state, mine=uid == row.requester,
                 can_decide=row.state == "pending" and uid != row.requester and str(uid) != row.target)
            for row in rows]


class ReviewDecision(BaseModel):
    approve: bool = Field(strict=True)


@router.post("/reviews/{key}", status_code=204)
async def review(key: UUID, payload: ReviewDecision, pair=Depends(session), ctx=Depends(get_tenant_context),
                 db: AsyncSession = Depends(get_db)):
    from app.services.independent_review import decide

    await decide(db, ctx, pair[1], key, payload.approve)
