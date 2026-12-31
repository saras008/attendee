"""One-use, context-bound Android Keystore proofs. Caller locks the account."""
import base64
import hashlib
from datetime import datetime, timedelta, timezone

from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.biometrics.services import biometric_verification
from app.biometrics.services.face_liveness import CHALLENGES
from app.core.config import get_settings
from app.core.device_sessions import enrollment_open, linked_employee
from app.core.security import hash_token
from app.models.entities import DeviceChallenge, Employee, InstallationKey, PersonalBinding
from app.permissions.context import TenantContext
from app.schemas.device_proofs import Challenge, RegistrationCapture
from app.services.device_notices import queue_notice
from app.services.apk_security import assess
from app.services.play_integrity import observe
from app.services import device_replacements as replacements
from app.services.audit_service import log_audit
from app.services.personal_bindings import activate_verified_key


def parse_key(encoded):
    try:
        raw = base64.b64decode(encoded, validate=True)
        key = serialization.load_der_public_key(raw)
        if (isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1)
                and raw == key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)):
            return raw, key
    except (ValueError, UnsupportedAlgorithm):
        pass
    raise HTTPException(422, "invalid_installation_key")


def signing_bytes(operation, row, transfer=None):
    suffix = f"/{transfer.id}" if transfer else ""
    return f"smart-attendance/v1/{operation}/{row.id}/{row.digest}/{int(row.expires_at.timestamp())}{suffix}".encode()


async def prove(db, user, installation, *, pipeline=None, refresh=None, intent=None, transfer=None):
    settings = get_settings()
    if not settings.device_proofs_enabled or not installation:
        raise HTTPException(403, "device_proof_required")
    raw, key = parse_key(installation.public_key)
    fingerprint = hashlib.sha256(raw).hexdigest()
    reference = hash_token(str(installation.installation_id))
    employees = (await db.scalars(select(Employee.id).where(*linked_employee(user)).with_for_update())).all()
    if len(employees) != 1:
        raise HTTPException(403, "employee_required")
    ctx = TenantContext(user=user, employee_id=employees[0])
    binding_id = None
    prior = item = None
    if intent:
        replacements.require_replacements()
        prior = await replacements.current(db, user, ctx.employee_id)
        operation = intent
    elif user.binding_migrated_at:
        binding_id = await db.scalar(select(PersonalBinding.id).join(
            InstallationKey, InstallationKey.id == PersonalBinding.key_id
        ).where(
            PersonalBinding.organization_id == user.organization_id, PersonalBinding.user_id == user.id,
            PersonalBinding.employee_id == ctx.employee_id, PersonalBinding.state == "active",
            InstallationKey.organization_id == user.organization_id, InstallationKey.purpose == "personal",
            InstallationKey.installation_hash == reference, InstallationKey.public_key == raw,
        ))
        if transfer:
            if not binding_id or binding_id != transfer.prior_id:
                raise HTTPException(403, "old_device_required")
            operation = "approve-transfer"
        elif not binding_id and not refresh and settings.device_replacement_enabled:
            replacements.require_replacements()
            prior = await replacements.current(db, user, ctx.employee_id)
            item = await replacements.candidate(db, user, prior, fingerprint, reference)
            if not item or item.state != "approved":
                raise HTTPException(403, "device_recovery_required")
            operation = "activate"
        elif not binding_id or (refresh and refresh.binding_id != binding_id):
            raise HTTPException(403, "device_recovery_required")
        else:
            operation = "refresh" if refresh else "login"
    else:
        if (refresh or not settings.device_registration_enabled
                or not await enrollment_open(db, user)):
            raise HTTPException(403, "registration_disabled")
        operation = "register"

    if operation in {"transfer", "recovery", "activate", "approve-transfer"} and not await enrollment_open(db, user):
        raise HTTPException(403, "replacement_disabled")

    play_requested = bool(settings.play_integrity_access_token_file) and operation in {"login", "register", "activate"}
    face_required = operation in {"register", "activate"} or intent in {"transfer", "recovery", "lost"}
    if face_required and not pipeline:
        raise HTTPException(503, "verification_unavailable")

    def digest(verification_id):
        return hash_token("|".join(map(str, (
            operation, user.organization_id, user.id, user.token_version, ctx.employee_id,
            reference, fingerprint, binding_id, refresh.id if refresh else None, verification_id,
            prior.id if prior else None, prior.state if prior else None,
            item.id if item else None, transfer.id if transfer else None,
            transfer.fingerprint if transfer else None, transfer.installation_hash if transfer else None,
        ))))

    proof = installation.proof
    if not proof:
        await db.execute(delete(DeviceChallenge).where(DeviceChallenge.organization_id == user.organization_id,
                                                       DeviceChallenge.expires_at <= func.now()))
        registration = verification_id = None
        expiry = datetime.now(timezone.utc) + timedelta(minutes=2)
        if face_required:
            session, token, nonce = await biometric_verification.create_session(db, ctx, pipeline)
            verification_id = session.id
            expiry = min(expiry, session.expires_at, session.challenge_expires_at)
            registration = RegistrationCapture(session_token=token, nonce=nonce,
                challenge_type=session.challenge_type, instruction=CHALLENGES[session.challenge_type])
        row = DeviceChallenge(user_id=user.id, organization_id=user.organization_id,
                              verification_id=verification_id, digest=digest(verification_id), expires_at=expiry)
        db.add(row)
        await db.flush()
        if face_required:
            await queue_notice(db, user.organization_id, user.id, row.id, operation)
        result = Challenge(play_integrity_requested=play_requested,
                           apk_evidence_requested=settings.apk_security_mode != "off",
                           operation=operation, challenge_id=row.id, expires_at=expiry, registration=registration,
                           signing_bytes=base64.b64encode(signing_bytes(operation, row, transfer)).decode())
        await db.commit()
        return result

    row = await db.scalar(delete(DeviceChallenge).where(
        DeviceChallenge.id == proof.challenge_id, DeviceChallenge.user_id == user.id,
        DeviceChallenge.organization_id == user.organization_id,
        DeviceChallenge.expires_at > func.clock_timestamp(),
    ).returning(DeviceChallenge))
    if not row or row.digest != digest(row.verification_id):
        raise HTTPException(409, "stale_device_challenge")
    try:
        key.verify(base64.b64decode(proof.signature, validate=True), signing_bytes(operation, row, transfer),
                   ec.ECDSA(hashes.SHA256()))
    except (InvalidSignature, ValueError):
        await log_audit(db, ctx, action="device.invalid_signature", resource_type="device_challenge",
                        resource_id=row.id)
        await db.commit()
        raise HTTPException(403, "invalid_device_signature") from None
    verified_build = await assess(db, user, operation, proof.apk, signing_bytes(operation, row, transfer), key)
    if play_requested:
        verdict = await observe(settings, proof.play_integrity_token, signing_bytes(operation, row, transfer))
        await log_audit(db, ctx, action=f"device.integrity.{verdict}", resource_type="device_challenge",
                        resource_id=row.id)
    if intent == "status":
        return await replacements.status(db, user, ctx.employee_id, fingerprint, reference)
    if face_required:
        if not proof.capture or not row.verification_id:
            raise HTTPException(403, "registration_capture_required")
        attempt = await biometric_verification.verify(db, ctx, row.verification_id, proof.capture, pipeline)
        if attempt.verification_status != "verified" or attempt.liveness_status != "accepted":
            await db.commit()
            raise HTTPException(403, "registration_verification_failed")
        if datetime.now(timezone.utc) >= row.expires_at:
            await db.commit()
            raise HTTPException(409, "stale_device_challenge")
        if intent:
            return await replacements.submit(db, user, prior, intent, fingerprint, reference, attempt.id)
        if item:
            if item.expires_at <= datetime.now(timezone.utc) or not item.decided_by:
                raise HTTPException(409, "approval_expired")
            item.state, item.redeemed_at = "redeemed", datetime.now(timezone.utc)
            await replacements.audit(db, item, user.id)
        key_id = await db.scalar(insert(InstallationKey).values(
            organization_id=user.organization_id, installation_hash=reference, fingerprint=fingerprint,
            public_key=raw, purpose="personal", assurance="unknown",
            model=installation.model, os_version=installation.os_version,
            verified_build=verified_build, app_version=installation.app_version, last_seen_at=datetime.now(timezone.utc),
        ).on_conflict_do_nothing().returning(InstallationKey.id))
        if not key_id:
            raise HTTPException(409, "installation_unavailable")
        binding = await activate_verified_key(db, user=user, key_id=key_id, expected_binding_id=(
            prior.id if prior and not prior.ended_at else None
        ), actor_id=user.id, reason=f"Verified {item.kind}" if item else "Verified first registration")
        await queue_notice(db, user.organization_id, user.id, binding.id, "replaced" if item else "registered")
        binding_id = binding.id
    else:
        await db.execute(update(InstallationKey).where(
            InstallationKey.organization_id == user.organization_id,
            InstallationKey.id == select(PersonalBinding.key_id).where(PersonalBinding.id == binding_id).scalar_subquery(),
        ).values(verified_build=verified_build, last_seen_at=datetime.now(timezone.utc),
                 **installation.model_dump(include={"model", "os_version", "app_version"}, exclude_none=True)))
    return binding_id
