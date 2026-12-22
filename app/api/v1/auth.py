from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.schemas.errors import RATE_LIMITED_RESPONSES
from app.core.security import (
    verify_password, create_access_token, new_refresh_token, hash_token,
)
from app.models.entities import User, RefreshToken
from app.schemas import LoginRequest, RefreshRequest, TokenResponse, UserResponse
from app.services.device_binding_service import enforce_or_bind_device, hash_device_id

router = APIRouter(prefix="/auth", tags=["Authentication"])
settings = get_settings()


@router.post("/login", response_model=TokenResponse, responses=RATE_LIMITED_RESPONSES)
async def login(payload: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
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

    device = await enforce_or_bind_device(
        db,
        user=user,
        device_id=payload.device_id,
        device_platform=payload.device_platform,
        device_label=payload.device_label,
    )
    raw_refresh = new_refresh_token()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=settings.refresh_token_expire_days)
    db.add(RefreshToken(
        user_id=user.id,
        user_device_id=device.id if device else None,
        token_hash=hash_token(raw_refresh),
        expires_at=expires,
        family_id=uuid4(),
    ))
    await db.execute(update(User).where(User.id == user.id)
                     .values(last_login_at=func.greatest(User.last_login_at, now))
                     .execution_options(synchronize_session=False))
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(str(user.id), user.token_version),
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        device_bound=device is not None or not settings.device_binding_required,
        device_reset_required=False,
    )


@router.post("/refresh", response_model=TokenResponse, responses=RATE_LIMITED_RESPONSES)
async def refresh(payload: RefreshRequest, db: AsyncSession = Depends(get_db)):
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
    now = datetime.now(timezone.utc)
    if not stored:
        raise HTTPException(status_code=401, detail="Invalid refresh token")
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

    user = await db.get(User, stored.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    device = None
    if settings.device_binding_required and settings.device_binding_enforce_on_refresh:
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
        expires_at=expires, family_id=stored.family_id,
    ))
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(str(user.id), user.token_version),
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        device_bound=(device is not None) or (stored.user_device_id is not None) or not settings.device_binding_required,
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
