"""Administrator-assisted enrollment for web accounts."""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.endpoints.device_management import admin_scope
from app.api.v1.endpoints.web_security import session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.device_sessions import web_roles
from app.core.rate_limit import enforce_rate_limit
from app.models.entities import Role, SecurityProfile, User, UserRole, WebChallenge
from app.permissions.context import TenantContext
from app.permissions.dependencies import require_org_admin
from app.services.audit_service import log_audit
from app.services.web_factors import reset_factors, revoke_web
from app.services.web_security import WebInput, WebProof, ceremony, profile_for

router = APIRouter(prefix="/admin/users", tags=["Web security"])


class Enrollment(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    operation: Literal["issue", "reissue", "reset"]
    verified_email: EmailStr
    identity_verified: Literal[True]
    reason: str = Field(default="", max_length=500)
    web_origin: str = Field(max_length=300)
    proof: WebProof | None = None
    otp: str | None = Field(default=None, pattern=r"^[0-9]{6}$", repr=False)


async def target(user_id: UUID, response: Response, ctx: TenantContext = Depends(require_org_admin),
                 db: AsyncSession = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    if not get_settings().web_mfa_enabled:
        raise HTTPException(409, "2FA web belum diaktifkan di server.")
    if user_id == ctx.user.id:
        raise HTTPException(403, "Minta administrator lain mengelola 2FA Anda.")
    user = await db.scalar(select(User).where(
        User.id == user_id, User.is_active.is_(True), admin_scope(ctx, User.organization_id)
    ).with_for_update())
    if not user:
        raise HTTPException(404, "Akun tidak tersedia.")
    roles = await web_roles(db, user)
    # A privileged grant on any organization protects the entire account.
    privileged = not ctx.is_super_admin and await db.scalar(
        select(UserRole.id).join(Role, Role.id == UserRole.role_id).where(
            UserRole.user_id == user.id, Role.name == "super_admin"
        ).limit(1)
    )
    if not roles or privileged:
        raise HTTPException(403, "Tidak dapat mengelola 2FA akun ini.")
    return user, await profile_for(db, user)


def status(profile):
    if profile and profile.registered_at:
        return "active"
    if profile and profile.enrollment_hash:
        if profile.enrollment_until and profile.enrollment_until > datetime.now(timezone.utc):
            return "pending"
        return "expired"
    return "inactive"


@router.get("/{user_id}/mfa")
async def read_mfa(pair=Depends(session), account=Depends(target)):
    _, profile = account
    state = status(profile)
    return {"status": state, "expires_at": profile.enrollment_until if state == "pending" else None}


@router.post("/{user_id}/mfa")
async def manage_mfa(payload: Enrollment, request: Request, pair=Depends(session), account=Depends(target),
                     ctx: TenantContext = Depends(require_org_admin), db: AsyncSession = Depends(get_db)):
    actor, current = pair
    user, profile = account
    await enforce_rate_limit(f"ratelimit:web-step-up:{actor.id}", 10, 60, fail_closed=True)
    state = status(profile)
    expected = {"active": "reset", "inactive": "issue"}.get(state, "reissue")
    if payload.operation != expected:
        raise HTTPException(409, "Status 2FA berubah. Buka kembali dialog.")
    if expected == "reset" and len(payload.reason) < 3:
        raise HTTPException(422, "Alasan reset diperlukan.")
    if profile and profile.verified_email != payload.verified_email:
        raise HTTPException(409, "Email tidak cocok dengan alamat terverifikasi.")
    verification = WebInput(web_origin=payload.web_origin, proof=payload.proof, otp=payload.otp)
    prompt = await ceremony(db, actor, verification, family=current.family_id,
                            purpose=f"mfa:{user.id}:{expected}:{payload.verified_email}")
    if prompt:
        return prompt

    now = datetime.now(timezone.utc)
    from app.services.independent_review import account_review
    await account_review(db, ctx, user, "MFA " + expected, [
        state, payload.verified_email, payload.web_origin, payload.reason,
        profile.registered_at if profile else None, profile.enrollment_until if profile else None,
    ])
    current.mfa_at = now
    if not profile:
        profile = SecurityProfile(user_id=user.id, organization_id=user.organization_id,
                                  verified_email=payload.verified_email)
        db.add(profile)
    if expected == "reset":
        await revoke_web(db, user, "web.admin_reset_sessions_revoked", now)
    await db.execute(delete(WebChallenge).where(WebChallenge.user_id == user.id))
    ticket = reset_factors(profile, now)
    await log_audit(db, ctx, organization_id=user.organization_id, resource_type="user",
                    resource_id=user.id, request=request, action=f"security.mfa_{expected}",
                    before={"status": state}, after={"status": "pending", "reason": payload.reason})
    expires_at = profile.enrollment_until
    await db.commit()
    return {"action": "issued", "ticket": ticket, "expires_at": expires_at}
