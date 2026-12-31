"""Internal lifecycle primitives. Call only after authorization and identity proof.
The caller owns the transaction, including approval consumption and audit.
"""
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import create_access_token, hash_token, new_refresh_token
from app.schemas import TokenResponse
from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import DeviceReplacement, Employee, InstallationKey, PersonalBinding, RefreshToken, User
from app.core.device_sessions import allows_multiple_browsers, linked_employee, requires_web_mfa
from app.services.audit_service import log_audit
from app.services.device_notices import queue_notice


async def lock_owner(db: AsyncSession, user: User) -> User:
    owner = await db.scalar(select(User).where(
        User.id == user.id, User.organization_id == user.organization_id
    ).with_for_update().execution_options(populate_existing=True))
    if not owner:
        raise ForbiddenError("Invalid binding owner")
    return owner


async def _record(db, binding):
    await db.flush()
    await log_audit(
        db, ctx=None, action=f"device.{binding.state}", resource_type="personal_binding",
        resource_id=binding.id, organization_id=binding.organization_id,
        actor_id=binding.actor_id, after={"reason": binding.reason},
    )


async def _transition(db, binding, state, actor_id, reason):
    now = datetime.now(timezone.utc)
    binding.state, binding.actor_id, binding.reason = state, actor_id, reason
    if state == "suspended":
        binding.suspended_at = now
    else:
        binding.ended_at = now
    await db.execute(update(RefreshToken).where(
        RefreshToken.binding_id == binding.id, RefreshToken.revoked_at.is_(None)
    ).values(revoked_at=now))
    await db.execute(update(DeviceReplacement).where(
        DeviceReplacement.organization_id == binding.organization_id,
        DeviceReplacement.prior_id == binding.id,
        DeviceReplacement.state.in_(("pending", "approved")),
    ).values(state="cancelled"))
    await _record(db, binding)
    if state in {"suspended", "revoked"}:
        await queue_notice(db, binding.organization_id, binding.user_id, binding.id, state)


async def restrict_binding(db: AsyncSession, *, user: User, binding_id: UUID,
                           actor_id: UUID, reason: str, state: str) -> None:
    owner = await lock_owner(db, user)
    binding = await db.scalar(select(PersonalBinding).where(
        PersonalBinding.id == binding_id, PersonalBinding.user_id == owner.id,
        PersonalBinding.organization_id == owner.organization_id,
        PersonalBinding.ended_at.is_(None),
    ).with_for_update().execution_options(populate_existing=True))
    if (not binding or state not in {"suspended", "revoked"}
            or state == binding.state or not reason.strip()):
        raise ConflictError("Invalid device transition")
    await _transition(db, binding, state, actor_id, reason)


async def activate_verified_key(db: AsyncSession, *, user: User, key_id: UUID,
                                expected_binding_id: UUID | None, actor_id: UUID,
                                reason: str) -> PersonalBinding:
    """Only for a server-verified installation. Never called by password login."""
    owner = await lock_owner(db, user)
    employee = await db.scalar(select(Employee).where(*linked_employee(owner)).with_for_update())
    key = await db.scalar(select(InstallationKey).where(
        InstallationKey.id == key_id, InstallationKey.organization_id == owner.organization_id,
        InstallationKey.purpose == "personal",
    ).with_for_update())
    if not owner.is_active or not employee or not key or not reason.strip():
        raise ForbiddenError("Invalid installation or employee")
    current = await db.scalar(select(PersonalBinding).where(
        PersonalBinding.user_id == owner.id, PersonalBinding.organization_id == owner.organization_id,
        PersonalBinding.ended_at.is_(None),
    ).with_for_update().execution_options(populate_existing=True))
    if (current.id if current else None) != expected_binding_id or (current and current.key_id == key.id):
        raise ConflictError("Binding changed")
    try:
        async with db.begin_nested():
            if current:
                await _transition(db, current, "replaced", actor_id, reason)
            if owner.binding_migrated_at is None:
                owner.binding_migrated_at = datetime.now(timezone.utc)
                await db.execute(update(RefreshToken).where(
                    RefreshToken.user_id == owner.id, RefreshToken.audience.is_(None),
                    RefreshToken.revoked_at.is_(None),
                ).values(revoked_at=owner.binding_migrated_at))
            binding = PersonalBinding(
                organization_id=owner.organization_id, user_id=owner.id, employee_id=employee.id,
                key_id=key.id, state="active", actor_id=actor_id, reason=reason,
            )
            db.add(binding)
            await _record(db, binding)
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise ConflictError("Installation or employee already bound") from exc
        raise
    return binding


async def start_session(db: AsyncSession, user: User, *, audience: str | None,
                        legacy_device_id: UUID | None = None, binding_id: UUID | None = None,
                        signed_login: bool = False, trusted_dashboard: bool = False,
                        verified_browser_id: UUID | None = None, web_method: str = "webauthn",
                        legacy_mobile: bool = False) -> TokenResponse:
    """Called after authentication with the owner locked and the audience chosen by the server."""
    settings = get_settings()
    if verified_browser_id and audience != "web":
        raise ForbiddenError("Invalid browser scope")
    if not user.is_active or (audience is None and user.binding_migrated_at is not None):
        raise ForbiddenError("Invalid session scope")
    if user.binding_migrated_at is None and audience and not verified_browser_id and not (
        audience == "web" and trusted_dashboard and await allows_multiple_browsers(db, user)
        and not await requires_web_mfa(db, user)
    ):
        raise ForbiddenError("Invalid session scope")
    if audience == "mobile":
        active = await db.scalar(select(PersonalBinding.id).join(
            Employee, Employee.id == PersonalBinding.employee_id
        ).where(
            PersonalBinding.id == binding_id, PersonalBinding.user_id == user.id,
            PersonalBinding.organization_id == user.organization_id,
            PersonalBinding.state == "active", *linked_employee(user),
        ))
        if not active:
            raise ForbiddenError("Active personal binding required")
    family_id = uuid4()
    raw_refresh = new_refresh_token()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(days=settings.refresh_token_expire_days)
    db.add(RefreshToken(
        user_id=user.id,
        user_device_id=legacy_device_id, binding_id=binding_id,
        token_hash=hash_token(raw_refresh),
        expires_at=min(expires, now + timedelta(hours=12)) if audience == "web" else expires,
        web_activity_at=now if audience == "web" else None,
        family_id=family_id, audience=audience,
        browser_id=verified_browser_id, mfa_at=now if signed_login or verified_browser_id else None,
        mfa_method="legacy_mobile" if legacy_mobile else web_method if verified_browser_id else "password_installation" if signed_login else None,
    ))
    await db.execute(update(User).where(User.id == user.id)
                     .values(last_login_at=func.greatest(User.last_login_at, now))
                     .execution_options(synchronize_session=False))
    await db.flush()

    return TokenResponse(
        access_token=create_access_token(str(user.id), user.token_version,
                                         audience=audience, family_id=family_id if audience or legacy_mobile else None, binding_id=binding_id),
        refresh_token=raw_refresh,
        expires_in=settings.access_token_expire_minutes * 60,
        device_bound=bool(binding_id or legacy_device_id) or not settings.device_binding_required,
        device_reset_required=False,
    )
