import hashlib
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, ValidationError
from app.models.entities import RefreshToken, User, UserDevice
from app.services.audit_service import log_audit
from app.services.personal_bindings import lock_owner


def hash_device_id(device_id: str) -> str:
    settings = get_settings()
    if not settings.secret_key:
        raise RuntimeError("Device binding requires the API identity")
    # HMAC-like hash with server secret as pepper; never persist raw device ID.
    payload = f"{settings.secret_key}:{device_id}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


async def get_active_device(db: AsyncSession, user_id: UUID) -> UserDevice | None:
    return await db.scalar(
        select(UserDevice).where(UserDevice.user_id == user_id, UserDevice.status == "active")
    )


async def enforce_or_bind_device(
    db: AsyncSession,
    *,
    user: User,
    device_id: str | None,
    device_platform: str | None = None,
    device_label: str | None = None,
) -> UserDevice | None:
    """Phase 1: additive and feature-flagged.

    - If device binding is not required, do nothing.
    - If required, device_id must be present; bind first device or reject mismatches.
    """
    settings = get_settings()
    if not settings.device_binding_required:
        return None
    if not device_id:
        raise ValidationError("device_id is required when device binding is enabled")

    device_hash = hash_device_id(device_id)
    active = await get_active_device(db, user.id)
    now = _now()
    if active is None:
        device = UserDevice(
            user_id=user.id,
            organization_id=user.organization_id,
            device_id_hash=device_hash,
            device_platform=device_platform,
            device_label=device_label,
            status="active",
            bound_at=now,
            last_seen_at=now,
            metadata_json={},
        )
        db.add(device)
        await db.flush()
        await log_audit(
            db,
            ctx=None,
            action="account.device_bound",
            resource_type="user_device",
            resource_id=device.id,
            organization_id=user.organization_id,
            actor_id=user.id,
            after={"device_platform": device_platform, "status": "active"},
        )
        return device

    if active.device_id_hash != device_hash:
        await log_audit(
            db,
            ctx=None,
            action="account.device_mismatch",
            resource_type="user_device",
            resource_id=active.id,
            organization_id=user.organization_id,
            actor_id=user.id,
            after={"status": "rejected"},
        )
        raise ForbiddenError("Login blocked: account is bound to another device")

    active.last_seen_at = now
    if device_platform:
        active.device_platform = device_platform
    if device_label:
        active.device_label = device_label
    await db.flush()
    return active


async def reset_device_binding(
    db: AsyncSession,
    *,
    user: User,
    actor_user_id: UUID,
    reason: str,
) -> None:
    user = await lock_owner(db, user)
    if user.binding_migrated_at is not None:
        raise ForbiddenError("Verified bindings require device recovery")
    now = _now()
    active = await get_active_device(db, user.id)
    if active is not None:
        active.status = "replaced"
        active.revoked_at = now
        active.revoked_by = actor_user_id
        active.revoke_reason = reason
    user.token_version += 1
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await db.flush()
    await log_audit(
        db,
        ctx=None,
        action="account.device_reset",
        resource_type="user_account",
        resource_id=user.id,
        organization_id=user.organization_id,
        actor_id=actor_user_id,
        after={"reason": reason, "active_device_revoked": bool(active)},
    )
