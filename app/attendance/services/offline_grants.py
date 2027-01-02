"""A signed capture may arrive late. Never extend online session deadlines."""
import base64
from datetime import timedelta
from typing import NamedTuple
from hashlib import sha256

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select

from app.biometrics.services._common import hash_secret
from app.core.config import get_settings
from app.models.entities import AttendanceSession, InstallationKey, OfflineGrant, PersonalBinding


class GrantDecision(NamedTuple):
    grant: OfflineGrant | None
    denial: str | None
    session: AttendanceSession | None = None


async def authorize(db, ctx, employee, binding_id, item, now, *, recovery=False) -> GrantDecision:
    if not binding_id:
        if ctx.user.binding_migrated_at or item.grant_id or item.signed_capture or item.signature:
            return GrantDecision(None, "invalid_device_session")
        return GrantDecision(None, None)
    if not item.grant_id or not item.signed_capture or not item.signature:
        return GrantDecision(None, "offline_grant_required")
    row = (await db.execute(
        select(OfflineGrant, AttendanceSession, InstallationKey.public_key, PersonalBinding)
        .join(AttendanceSession, AttendanceSession.id == OfflineGrant.session_id)
        .join(PersonalBinding, PersonalBinding.id == OfflineGrant.binding_id)
        .join(InstallationKey, InstallationKey.id == PersonalBinding.key_id)
        .where(
            OfflineGrant.id == item.grant_id, OfflineGrant.binding_id == binding_id,
            AttendanceSession.id == item.session_id, AttendanceSession.employee_id == employee.id,
            AttendanceSession.organization_id == ctx.organization_id,
            AttendanceSession.event_type == item.event_type,
            AttendanceSession.session_token_hash == hash_secret(item.session_token),
            PersonalBinding.organization_id == ctx.organization_id, PersonalBinding.user_id == employee.user_id,
            PersonalBinding.employee_id == employee.id, PersonalBinding.state.in_(("suspended", "revoked", "replaced") if recovery else ("active",)),
        ).with_for_update(of=OfflineGrant)
    )).one_or_none()
    if not row:
        return GrantDecision(None, "invalid_offline_grant")
    grant, session, public_key, binding = row
    if recovery:
        cutoff = binding.suspended_at or binding.ended_at
        if not cutoff or item.device_timestamp > cutoff:
            return GrantDecision(None, "after_device_suspension")
    digest = sha256(item.signed_capture.encode()).hexdigest()
    error = verify_signature(public_key, grant.id, digest, item.signature)
    if error:
        return GrantDecision(None, error)
    if grant.consumed_at:
        return GrantDecision(grant, None if grant.digest == digest else "altered_event")
    # A completed online POST may have lost its response. Sync can acknowledge
    # its existing event, but the atomic engine cannot consume the session twice.
    if recovery and session.status not in {"issued", "cancelled"}:
        return GrantDecision(None, "inactive_attendance_session")
    if not grant.issued_at <= item.device_timestamp < grant.capture_until:
        return GrantDecision(None, "outside_grant_window")
    window = min(1440, grant.policy["offline_window_minutes"], get_settings().attendance_offline_window_minutes)
    if now - item.device_timestamp > timedelta(minutes=window) or now > grant.capture_until + timedelta(minutes=window):
        return GrantDecision(grant, "stale_offline_event")
    if item.biometric_evidence and item.biometric_evidence.direct_uploads:
        return GrantDecision(None, "signed_frames_required")
    grant.digest = digest
    return GrantDecision(grant, None, session)


def verify_signature(public_key, grant_id, digest, signature):
    message = f"smart-attendance/v1/offline/{grant_id}/{digest}".encode()
    try:
        key = serialization.load_der_public_key(public_key)
        if not isinstance(key, ec.EllipticCurvePublicKey):
            return "invalid_device_key"
        key.verify(base64.b64decode(signature, validate=True), message, ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        return "invalid_offline_signature"
    return None
