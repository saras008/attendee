"""Server policy for standalone APKs. Client heuristics never confer trust."""
import asyncio
import base64
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Annotated

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi import HTTPException
from OpenSSL import crypto
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import ApkRiskEvent
from app.services import android_attestation as attestation

Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class Signals(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    package: str = Field(max_length=128)
    version: int = Field(ge=0)
    signers: list[Digest] = Field(max_length=8)
    apk: Digest | None
    splits: bool
    root: bool
    emulator: bool
    debuggable: bool
    debugger: bool


@dataclass(frozen=True)
class Assessment:
    verdict: str
    reasons: tuple[str, ...]


def nonce_for(message, key, signals):
    public = key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(b"SA-APK-1\0" + message + b"\0" + public + b"\0" + signals.encode()).digest()


def evaluate(evidence, message, key, settings):
    if not evidence:
        return Assessment("unknown", ("evidence_missing",))
    try:
        nonce = nonce_for(message, key, evidence.signals)
        key.verify(base64.b64decode(evidence.signal_signature, validate=True), nonce, ec.ECDSA(hashes.SHA256()))
        report = Signals.model_validate_json(evidence.signals)
    except (InvalidSignature, ValueError):
        return Assessment("high", ("invalid_signal_proof",))

    high, review, unknown = [], [], []
    signers = {s.strip() for s in settings.apk_signer_sha256.split(",") if s.strip()}
    artifacts = {s.strip() for s in settings.apk_artifact_sha256.split(",") if s.strip()}
    if not signers or not artifacts:
        unknown.append("release_pins_missing")
    if report.package != attestation.expected_package(settings.app_env):
        high.append("package_mismatch")
    if report.version < settings.apk_min_version_code:
        high.append("outdated_release")
    if not report.signers or not report.apk:
        unknown.append("apk_metadata_missing")
    if signers and not set(report.signers) <= signers:
        high.append("signer_mismatch")
    if artifacts and report.apk and report.apk not in artifacts:
        high.append("artifact_mismatch")
    if report.splits:
        high.append("unexpected_split")
    if report.debuggable or report.debugger:
        high.append("debug_runtime")
    if report.root:
        review.append("root_indicators")
    if report.emulator:
        review.append("emulator_indicators")
    if report.root and report.emulator:
        high.append("multiple_risk_indicators")
    if not evidence.chain:
        unknown.append("attestation_unavailable")
    else:
        try:
            version, certified = attestation.verify(evidence.chain, evidence.key_signature or "", nonce, settings)
            if version != report.version:
                high.append("version_mismatch")
            if not certified or certified != set(report.signers) or (signers and not certified <= signers):
                high.append("attested_signer_mismatch")
        except attestation.TrustUnavailable:
            unknown.append("trust_data_unavailable")
        except attestation.Rejected as exc:
            high.append(str(exc))
        except (ValueError, KeyError, TypeError, IndexError, OverflowError, InvalidSignature,
                UnsupportedAlgorithm, x509.DuplicateExtension, x509.UnsupportedGeneralNameType,
                crypto.Error, crypto.X509StoreContextError):
            high.append("invalid_attestation")
    verdict = "high" if high else "unknown" if unknown else "review" if review else "low"
    return Assessment(verdict, tuple(high + unknown + review))


async def assess(db, user, operation, evidence, message, key):
    settings = get_settings()
    if settings.apk_security_mode == "off":
        return
    result = await asyncio.to_thread(evaluate, evidence, message, key, settings)
    # Loss reporting must stay available even on a replacement phone.
    blocked = (settings.apk_security_mode == "enforce" and operation not in {"lost", "status"}
               and result.verdict in {"high", "unknown"})
    db.add(ApkRiskEvent(organization_id=user.organization_id, user_id=user.id, operation=operation,
                        verdict=result.verdict, reasons=list(result.reasons), blocked=blocked))
    if blocked:
        # Only challenge consumption and the risk event precede this point.
        await db.commit()
        if "trust_data_unavailable" in result.reasons:
            raise HTTPException(503, "apk_verifier_unavailable")
        raise HTTPException(403, "apk_verification_required")
    if settings.apk_security_mode == "enforce" and result.verdict in {"low","review"}:
        return Signals.model_validate_json(evidence.signals).version
    return None


async def expire_events(db):
    await db.execute(delete(ApkRiskEvent).where(
        ApkRiskEvent.created_at <= datetime.now(timezone.utc) - timedelta(days=30)))
    await db.commit()


async def purge():
    while True:
        try:
            async with AsyncSessionLocal() as db:
                await expire_events(db)
        except Exception:
            logging.getLogger(__name__).error("APK risk retention task failed")
        await asyncio.sleep(3600)
