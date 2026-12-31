"""Password authentication and account locking precede each login ceremony."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import HTTPException
from fido2.server import Fido2Server, reject_cross_origin
from fido2.webauthn import (
    AttestedCredentialData, AuthenticationResponse, PublicKeyCredentialRpEntity,
    PublicKeyCredentialUserEntity, UserVerificationRequirement,
)
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.device_sessions import web_roles
from app.services.web_factors import authenticator, recover, revoke_web
from app.core.security import hash_token
from app.models.entities import SecurityProfile, WebBrowser, WebChallenge
from app.services.audit_service import log_audit
from app.services.personal_bindings import start_session

# The library logs credential IDs at INFO.
logging.getLogger("fido2.server").setLevel(logging.WARNING)


class WebProof(BaseModel):
    challenge_id: UUID
    credential: dict


class WebPrompt(BaseModel):
    action: str
    challenge_id: UUID | None = None
    options: dict | None = None
    allow_totp: bool = False
    setup_key: str | None = None
    recovery_codes: list[str] | None = None
    ticket: str | None = None


class WebInput(BaseModel):
    web_origin: str | None = Field(default=None, max_length=300)
    onboarding_code: str | None = Field(default=None, max_length=128, repr=False)
    proof: WebProof | None = None
    use_totp: bool = False
    otp: str | None = Field(default=None, pattern=r"^[0-9]{6}$", repr=False)
    recovery_code: str | None = Field(default=None, min_length=16, max_length=128, repr=False)
    export_request: bool = False


def server(origin=None):
    settings = get_settings()
    origin = origin or settings.web_mfa_origin
    if origin not in (settings.web_mfa_origin, settings.web_mfa_extra_origin):
        raise HTTPException(403, "web_origin_unavailable")
    parsed = urlsplit(origin)
    if (not parsed.hostname or parsed.username or parsed.password or parsed.path or parsed.query
            or parsed.fragment or (parsed.scheme != "https" and not (
                origin.startswith("http://localhost:") and parsed.hostname == "localhost"
                and settings.app_env.strip().lower() not in {"prod", "production"}))):
        raise HTTPException(503, "web_origin_unavailable")
    return Fido2Server(PublicKeyCredentialRpEntity(id=parsed.hostname, name="Smart Attendance"),
                       verify_origin=lambda value: value == origin, verify_top_origin=reject_cross_origin)


async def profile_for(db, user):
    return await db.scalar(select(SecurityProfile).where(
        SecurityProfile.user_id == user.id, SecurityProfile.organization_id == user.organization_id,
    ).with_for_update())


async def ceremony(db, user, payload, *, browser_hash=None, family=None, purpose=""):
    origin = payload.web_origin or get_settings().web_mfa_origin
    rp = server(origin)
    profile = await profile_for(db, user)
    allow_totp = "super_admin" not in await web_roles(db, user)
    if not profile:
        if payload.onboarding_code or family:
            raise HTTPException(403, "independent_onboarding_required")
        return WebPrompt(action="onboarding", allow_totp=allow_totp)
    now = datetime.now(timezone.utc)
    if payload.recovery_code and not family:
        ticket = await recover(db, user, profile, payload.recovery_code, now)
        return WebPrompt(action="recovered", ticket=ticket, allow_totp=allow_totp)
    primary = profile.credential_origin or get_settings().web_mfa_origin
    key = profile.credential if origin == primary else None
    if origin != primary and origin in (profile.additional_keys or {}):
        key = bytes.fromhex(profile.additional_keys[origin])
    linking = bool(profile.credential and not key)
    allow_totp = allow_totp and not linking
    register = profile.registered_at is None or linking
    if register and family:
        raise HTTPException(403, "passkey_required")
    if register:
        if not payload.onboarding_code:
            return WebPrompt(action="onboarding", allow_totp=allow_totp)
        if (profile.enrollment_origin not in (None, origin)
                or (linking and profile.enrollment_origin != origin)
                or not profile.enrollment_until or profile.enrollment_until <= now
                or not secrets.compare_digest(profile.enrollment_hash or "", hash_token(payload.onboarding_code))):
            raise HTTPException(403, "onboarding_code_invalid")
    if (register and payload.use_totp) or (not register and not profile.credential):
        if not allow_totp:
            raise HTTPException(403, "passkey_required")
        setup_key = authenticator(profile, payload.otp, now)
        if not payload.otp:
            await db.commit()
            return WebPrompt(action="totp", setup_key=setup_key)
        if register:
            return await finish_registration(db, user, profile, now, "totp")
        return None
    credentials = [] if register else [AttestedCredentialData(key)]
    action = "register" if register else "authenticate"
    scope = hash_token("|".join(map(str, (user.id, user.organization_id, user.token_version,
        family, browser_hash, action, payload.export_request, profile.enrollment_hash, profile.credential_hash, origin))))
    if purpose:
        scope = hash_token(f"{scope}:{purpose}")
    uv = UserVerificationRequirement.REQUIRED
    if not payload.proof:
        if register:
            options, state = rp.register_begin(PublicKeyCredentialUserEntity(
                id=user.id.bytes, name=user.email, display_name=user.full_name), user_verification=uv)
        else:
            options, state = rp.authenticate_begin(credentials, user_verification=uv)
        await db.execute(delete(WebChallenge).where(WebChallenge.organization_id == user.organization_id,
                                                     WebChallenge.expires_at <= func.now()))
        row = WebChallenge(user_id=user.id, organization_id=user.organization_id, scope=scope,
                           state=state, expires_at=now + timedelta(minutes=2))
        db.add(row)
        await db.flush()
        prompt = WebPrompt(action=action, challenge_id=row.id, options=dict(options)["publicKey"])
        await db.commit()
        return prompt

    row = await db.scalar(delete(WebChallenge).where(
        WebChallenge.id == payload.proof.challenge_id, WebChallenge.scope == scope,
        WebChallenge.user_id == user.id, WebChallenge.organization_id == user.organization_id,
        WebChallenge.expires_at > func.clock_timestamp(),
    ).returning(WebChallenge))
    if not row:
        raise HTTPException(409, "web_challenge_expired")
    try:
        if register:
            auth = rp.register_complete(row.state, payload.proof.credential)
            credential = auth.credential_data
        else:
            response = AuthenticationResponse.from_dict(payload.proof.credential)
            if response.response.user_handle not in (None, user.id.bytes):
                raise ValueError("Wrong user")
            rp.authenticate_complete(row.state, credentials, response)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OverflowError):
        await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                        action="web.proof_rejected", resource_type="web_challenge", resource_id=row.id)
        await db.commit()
        raise HTTPException(403, "passkey_invalid") from None
    if register:
        if linking:
            profile.additional_keys = {**(profile.additional_keys or {}), origin: bytes(credential).hex()}
            profile.enrollment_hash = profile.enrollment_until = profile.enrollment_origin = None
            await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                            action="web.passkey_linked", resource_type="user", resource_id=user.id)
            await db.commit()
            return WebPrompt(action="linked")
        profile.credential_origin = origin
        profile.credential = bytes(credential)
        profile.credential_hash = hashlib.sha256(credential.credential_id).hexdigest()
        profile.totp_seed = profile.totp_counter = None
        return await finish_registration(db, user, profile, now, "passkey")
    return None


async def finish_registration(db, user, profile, now, method):
    codes = [secrets.token_urlsafe(18) for _ in range(10)]
    profile.recovery_hashes = [hash_token(code) for code in codes]
    profile.registered_at = now
    profile.enrollment_origin = None
    profile.enrollment_hash = profile.enrollment_until = None
    try:
        await revoke_web(db, user, f"web.{method}_registered", now)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise HTTPException(409, "passkey_unavailable") from None
    return WebPrompt(action="registered", recovery_codes=codes)


async def web_login(db, user, payload):
    if not payload.device_id:
        raise HTTPException(403, "browser_required")
    browser_hash = hash_token(payload.device_id)
    prompt = await ceremony(db, user, payload, browser_hash=browser_hash)
    if prompt:
        return prompt
    browser = await db.scalar(select(WebBrowser).where(
        WebBrowser.organization_id == user.organization_id, WebBrowser.user_id == user.id,
        WebBrowser.browser_hash == browser_hash))
    if not browser:
        browser = WebBrowser(user_id=user.id, organization_id=user.organization_id, browser_hash=browser_hash)
        db.add(browser)
    browser.last_login = datetime.now(timezone.utc)
    await db.flush()
    method = "webauthn" if (await profile_for(db, user)).credential else "totp"
    tokens = await start_session(db, user, audience="web", verified_browser_id=browser.id, web_method=method)
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.passkey_login" if method == "webauthn" else "web.totp_login", resource_type="web_browser", resource_id=browser.id)
    await db.commit()
    return tokens
