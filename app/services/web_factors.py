"""Second factors. Callers hold the account and profile locks."""
import base64
import secrets
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from fastapi import HTTPException
from sqlalchemy import delete, func, update

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import RefreshToken, WebChallenge
from app.services.audit_service import log_audit


def seed_cipher(profile):
    key = HKDF(algorithm=hashes.SHA256(), length=32, salt=profile.organization_id.bytes,
               info=b"web-totp-v1").derive(get_settings().secret_key.encode())
    return AESGCM(key)


def authenticator(profile, otp, now):
    if profile.totp_seed is None:
        if otp or profile.registered_at:
            raise HTTPException(403, "authenticator_unavailable")
        nonce = secrets.token_bytes(12)
        profile.totp_seed = nonce + seed_cipher(profile).encrypt(nonce, secrets.token_bytes(20), profile.user_id.bytes)
    data = profile.totp_seed
    seed = seed_cipher(profile).decrypt(data[:12], data[12:], profile.user_id.bytes)
    if not otp:
        return None if profile.registered_at else base64.b32encode(seed).decode()
    verifier = TOTP(seed, 6, hashes.SHA1(), 30)
    counter = int(now.timestamp()) // 30
    for tick in (counter, counter - 1, counter + 1):
        if tick > (profile.totp_counter or 0) and secrets.compare_digest(verifier.generate(tick * 30), otp.encode()):
            profile.totp_counter = tick
            return None
    raise HTTPException(403, "otp_invalid")


async def revoke_web(db, user, action, now):
    await db.execute(update(RefreshToken).where(
        RefreshToken.user_id == user.id, RefreshToken.audience == "web",
        RefreshToken.revoked_at.is_(None)).values(revoked_at=now))
    await log_audit(db, None, organization_id=user.organization_id, actor_id=user.id,
                    action=action, resource_type="user", resource_id=user.id)


async def recover(db, user, profile, code, now):
    if not profile.registered_at or hash_token(code) not in (profile.recovery_hashes or []):
        raise HTTPException(403, "recovery_invalid")
    from app.permissions.context import TenantContext
    from app.services.independent_review import account_review
    await account_review(db, TenantContext(user=user), user, "Pemulihan akun",
                         [profile.registered_at, hash_token(code)])
    ticket = reset_factors(profile, now)
    await revoke_web(db, user, "web.recovery", now)
    await db.commit()
    return ticket


def reset_factors(profile, now):
    """Caller must verify recovery authority and revoke existing web sessions."""
    profile.recovery_hashes = []
    profile.additional_keys = {}
    profile.enrollment_origin = profile.credential_origin = None
    profile.credential = profile.credential_hash = profile.registered_at = None
    profile.totp_seed = profile.totp_counter = None
    ticket = secrets.token_urlsafe(32)
    profile.enrollment_hash = hash_token(ticket)
    profile.enrollment_until = now + timedelta(minutes=15)
    return ticket


def export_scope(family):
    return hash_token(f"client-export:{family}")


async def require_export_verification(db, ctx, request, *, mandatory=False):
    if not mandatory and (not ctx.is_client_viewer or not get_settings().web_mfa_enabled):
        return
    audience, family, _ = request.state.session_scope
    if audience != "web" or not family:
        raise HTTPException(403, "web_session_required")
    grant = await db.scalar(delete(WebChallenge).where(
        WebChallenge.user_id == ctx.user.id, WebChallenge.organization_id == ctx.user.organization_id,
        WebChallenge.scope == export_scope(family), WebChallenge.expires_at > func.clock_timestamp(),
    ).returning(WebChallenge.id))
    if not grant:
        raise HTTPException(403, "fresh_mfa_required")
    await db.commit()
