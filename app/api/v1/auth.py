from typing import Literal
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.core.security import (
    verify_password, create_access_token, new_refresh_token, hash_token,
)
from app.models.entities import User, RefreshToken, WebBrowser
from app.schemas import LoginRequest, RefreshRequest, TokenResponse, UserResponse
from app.services.device_binding_service import enforce_or_bind_device
from app.services.personal_bindings import lock_owner, start_session
from app.core.device_sessions import valid_session, requires_web_mfa
from app.services.web_security import WebInput, WebPrompt, web_login
from app.biometrics.services.pipeline import get_face_pipeline
from app.schemas.device_proofs import Challenge, Installation, ReplacementStatus
from app.services.device_proofs import prove

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


class BrowserLogin(LoginRequest, WebInput):
    pass


class DeviceLogin(LoginRequest):
    installation: Installation


class ReplacementLogin(DeviceLogin):
    intent: Literal["transfer", "recovery", "lost", "status"]


class DeviceRefresh(RefreshRequest):
    installation: Installation | None = None


async def _authenticate(payload, db):
    await enforce_rate_limit(
        f"ratelimit:login:{payload.email.lower()}",
        settings.login_rate_limit_max,
        settings.login_rate_limit_window_seconds,
        fail_closed=True,
    )
    result = await db.execute(select(User).where(User.email == payload.email.lower()))
    user = result.scalar_one_or_none()
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    original_hash = user.password_hash
    user = await lock_owner(db, user)
    if not user.is_active or user.password_hash != original_hash:
        raise HTTPException(status_code=401, detail="Sign in again")
    return user


@router.post("/device-replacement", response_model=Challenge | ReplacementStatus)
async def device_replacement(payload: ReplacementLogin, db: AsyncSession = Depends(get_db),
                             pipeline=Depends(get_face_pipeline)):
    user = await _authenticate(payload, db)
    return await prove(db, user, payload.installation, pipeline=pipeline, intent=payload.intent)


@router.post("/device-login", response_model=TokenResponse | Challenge, responses=RATE_LIMITED_RESPONSES)
async def device_login(payload: DeviceLogin, db: AsyncSession = Depends(get_db),
                       pipeline=Depends(get_face_pipeline)):
    user = await _authenticate(payload, db)
    result = await prove(db, user, payload.installation, pipeline=pipeline)
    if isinstance(result, Challenge):
        return result
    tokens = await start_session(db, user, audience="mobile", binding_id=result, signed_login=True)
    await db.commit()
    return tokens


@router.post("/login", response_model=TokenResponse | WebPrompt, responses=RATE_LIMITED_RESPONSES)
async def login(payload: BrowserLogin, request: Request, db: AsyncSession = Depends(get_db)):
    user = await _authenticate(payload, db)
    audience = None
    device = None
    protected = await requires_web_mfa(db, user)
    if user.binding_migrated_at is not None or protected:
        supplied = request.headers.get("X-Device-BFF-Key", "")
        if not settings.device_web_bff_key or not secrets.compare_digest(
            supplied.encode(), settings.device_web_bff_key.encode()
        ):
            raise HTTPException(status_code=403, detail="Verified device login required")
        if protected:
            return await web_login(db, user, payload)
        audience = "web"
    else:
        device = await enforce_or_bind_device(
            db, user=user, device_id=payload.device_id,
            device_platform=payload.device_platform, device_label=payload.device_label,
        )
    tokens = await start_session(db, user, audience=audience, legacy_device_id=device.id if device else None)
    await db.commit()
    return tokens


@router.post("/refresh", response_model=TokenResponse | Challenge, responses=RATE_LIMITED_RESPONSES)
async def refresh(payload: DeviceRefresh, db: AsyncSession = Depends(get_db)):
    await enforce_rate_limit(
        f"ratelimit:refresh:{hash_token(payload.refresh_token)[:32]}",
        settings.login_rate_limit_max,
        settings.login_rate_limit_window_seconds,
        fail_closed=True,
    )
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(payload.refresh_token))
    )
    stored = result.scalar_one_or_none()
    if stored:
        # Same lock order as migration, replacement and suspension.
        user = await db.scalar(select(User).where(User.id == stored.user_id).with_for_update())
        await db.refresh(stored, with_for_update=True)
    now = datetime.now(timezone.utc)
    if not stored:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if stored.browser_id and (not user or not payload.device_id or not await db.scalar(
        select(WebBrowser.id).where(
            WebBrowser.id == stored.browser_id, WebBrowser.user_id == stored.user_id,
            WebBrowser.organization_id == user.organization_id,
            WebBrowser.browser_hash == hash_token(payload.device_id),
        )
    )):
        raise HTTPException(401, "Browser verification required")
    if stored.revoked_at:
        await db.execute(
            update(RefreshToken)
            .where(
                RefreshToken.family_id == stored.family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )
        await db.commit()
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if stored.expires_at <= now:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    device = None
    if not await valid_session(db, user, stored.audience,
                               stored.family_id if stored.audience else None, stored.binding_id):
        raise HTTPException(status_code=401, detail="Invalid refresh token")
    if stored.audience == "mobile":
        result = await prove(db, user, payload.installation, refresh=stored)
        if isinstance(result, Challenge):
            return result
    if stored.audience is None and settings.device_binding_required and settings.device_binding_enforce_on_refresh:
        if not payload.device_id:
            raise HTTPException(status_code=400, detail="device_id is required when device binding is enabled")
        device = await enforce_or_bind_device(db, user=user, device_id=payload.device_id)
        if stored.user_device_id and device and stored.user_device_id != device.id:
            raise HTTPException(status_code=401, detail="Invalid refresh token")

    stored.revoked_at = now
    raw_refresh = new_refresh_token()
    expires = now + timedelta(days=settings.refresh_token_expire_days)
    db.add(RefreshToken(
        user_id=user.id,
        user_device_id=device.id if device else stored.user_device_id,
        token_hash=hash_token(raw_refresh),
        audience=stored.audience, binding_id=stored.binding_id,
        browser_id=stored.browser_id, mfa_at=stored.mfa_at, mfa_method=stored.mfa_method,
        expires_at=expires, family_id=stored.family_id,
    ))
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(str(user.id), user.token_version,
                                         audience=stored.audience, family_id=stored.family_id,
                                         binding_id=stored.binding_id),
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        device_bound=bool(stored.binding_id) or (device is not None) or (stored.user_device_id is not None) or not settings.device_binding_required,
        device_reset_required=False,
    )


@router.post("/logout", status_code=204)
async def logout(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(payload.refresh_token))
    )
    stored = result.scalar_one_or_none()
    if stored and not stored.revoked_at:
        stored.revoked_at = datetime.now(timezone.utc)
        await db.commit()
    return None


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)):
    return user
