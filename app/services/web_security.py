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
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import RefreshToken, SecurityProfile, WebBrowser, WebChallenge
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


class WebInput(BaseModel):
    onboarding_code: str | None = Field(default=None, max_length=128, repr=False)
    proof: WebProof | None = None


def server():
    settings = get_settings()
    origin = settings.web_mfa_origin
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


async def ceremony(db, user, payload, *, browser_hash=None, family=None):
    profile = await profile_for(db, user)
    if not profile:
        raise HTTPException(403, "independent_onboarding_required")
    register = profile.credential is None
    if register and family:
        raise HTTPException(403, "passkey_required")
    now = datetime.now(timezone.utc)
    if register:
        if not payload.onboarding_code:
            return WebPrompt(action="onboarding")
        if (not profile.enrollment_until or profile.enrollment_until <= now
                or not secrets.compare_digest(profile.enrollment_hash or "", hash_token(payload.onboarding_code))):
            raise HTTPException(403, "onboarding_code_invalid")
    rp = server()
    credentials = [] if register else [AttestedCredentialData(profile.credential)]
    action = "register" if register else "authenticate"
    scope = hash_token("|".join(map(str, (user.id, user.organization_id, user.token_version,
        family, browser_hash, action, profile.enrollment_hash, profile.credential_hash, get_settings().web_mfa_origin))))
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
        profile.credential = bytes(credential)
        profile.credential_hash = hashlib.sha256(credential.credential_id).hexdigest()
        profile.registered_at = now
        profile.enrollment_hash = profile.enrollment_until = None
        await db.execute(update(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.audience == "web",
            RefreshToken.revoked_at.is_(None)).values(revoked_at=now))
        await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                        action="web.passkey_registered", resource_type="user", resource_id=user.id)
        try:
            await db.commit()
        except IntegrityError:
            await db.rollback()
            raise HTTPException(409, "passkey_unavailable") from None
        return WebPrompt(action="registered")
    return None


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
    tokens = await start_session(db, user, audience="web", verified_browser_id=browser.id)
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action="web.passkey_login", resource_type="web_browser", resource_id=browser.id)
    await db.commit()
    return tokens
