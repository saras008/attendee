import asyncio
import base64
import logging
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationError
from app.models.entities import StorageProfile
from app.permissions.context import TenantContext
from app.services.audit_service import log_audit

logger = logging.getLogger("smart_attendance.storage_profiles")

STORAGE_BACKENDS = ("local", "s3")


@dataclass(frozen=True)
class StorageTarget:
    backend: str
    profile_id: UUID | None = None
    bucket: str | None = None
    region: str | None = None
    endpoint_url: str | None = None
    access_key_id: str | None = None
    secret_access_key: str | None = None


def _secret_key() -> bytes:
    raw = get_settings().storage_secret_key
    if not raw:
        raise ValidationError("STORAGE_SECRET_KEY must be set before S3 credentials can be stored")
    try:
        key = base64.b64decode(raw, validate=True)
    except ValueError as exc:
        raise ValidationError("STORAGE_SECRET_KEY must be base64 encoded") from exc
    if len(key) != 32:
        raise ValidationError("STORAGE_SECRET_KEY must decode to 32 bytes")
    return key


def _credential_aad(profile_id: UUID) -> bytes:
    return f"storage_profile:{profile_id}".encode()


def encrypt_credentials(profile_id: UUID, access_key_id: str, secret_access_key: str) -> tuple[bytes, bytes]:
    nonce = os.urandom(12)
    plaintext = f"{access_key_id}\n{secret_access_key}".encode()
    ciphertext = AESGCM(_secret_key()).encrypt(nonce, plaintext, _credential_aad(profile_id))
    return ciphertext, nonce


def decrypt_credentials(profile_id: UUID, ciphertext: bytes, nonce: bytes) -> tuple[str, str]:
    try:
        plaintext = AESGCM(_secret_key()).decrypt(nonce, ciphertext, _credential_aad(profile_id))
    except InvalidTag:
        raise ValidationError("Stored storage credentials could not be authenticated") from None
    access_key_id, secret_access_key = plaintext.decode("utf-8").split("\n", 1)
    return access_key_id, secret_access_key


def env_target() -> StorageTarget:
    settings = get_settings()
    return StorageTarget(
        backend=settings.attendance_evidence_storage_backend,
        profile_id=None,
        bucket=settings.attendance_evidence_s3_bucket,
        region=settings.attendance_evidence_s3_region,
        endpoint_url=settings.attendance_evidence_s3_endpoint_url,
        access_key_id=settings.attendance_evidence_s3_access_key_id,
        secret_access_key=settings.attendance_evidence_s3_secret_access_key,
    )


def _target_from_profile(profile: StorageProfile) -> StorageTarget:
    if get_settings().cluster_node:
        require_shared_storage(profile.backend, profile.endpoint_url)
    if profile.backend == "local":
        return StorageTarget(backend="local", profile_id=profile.id)
    if not (profile.credentials_ciphertext and profile.credentials_nonce):
        raise ValidationError("S3 storage profile has no credentials")
    access_key_id, secret_access_key = decrypt_credentials(
        profile.id, profile.credentials_ciphertext, profile.credentials_nonce
    )
    return StorageTarget(
        backend="s3",
        profile_id=profile.id,
        bucket=profile.bucket,
        region=profile.region,
        endpoint_url=profile.endpoint_url,
        access_key_id=access_key_id,
        secret_access_key=secret_access_key,
    )


async def _active_profile(db: AsyncSession) -> StorageProfile | None:
    return (
        await db.execute(select(StorageProfile).where(StorageProfile.is_active.is_(True)))
    ).scalar_one_or_none()


async def active_storage_backend(db: AsyncSession) -> str:
    profile = await _active_profile(db)
    return profile.backend if profile else get_settings().attendance_evidence_storage_backend


async def get_active_target(db: AsyncSession) -> StorageTarget:
    profile = await _active_profile(db)
    return env_target() if profile is None else _target_from_profile(profile)


async def get_target_for_profile_id(db: AsyncSession, profile_id: UUID | None) -> StorageTarget:
    if profile_id is None:
        return env_target()
    profile = await db.get(StorageProfile, profile_id)
    if profile is None:
        raise NotFoundError("Storage profile for this evidence is missing")
    return _target_from_profile(profile)


def build_s3_client(target: StorageTarget):
    try:
        import boto3  # type: ignore
    except Exception as exc:  # pragma: no cover - depends on env
        raise ValidationError("S3 evidence backend requires boto3 dependency") from exc
    kwargs: dict[str, Any] = {
        "service_name": "s3",
        "region_name": target.region,
        "endpoint_url": target.endpoint_url,
    }
    if target.access_key_id and target.secret_access_key:
        kwargs["aws_access_key_id"] = target.access_key_id
        kwargs["aws_secret_access_key"] = target.secret_access_key
    return boto3.client(**kwargs)


def _describe(profile: StorageProfile) -> dict[str, Any]:
    return {
        "id": str(profile.id),
        "backend": profile.backend,
        "label": profile.label,
        "bucket": profile.bucket,
        "region": profile.region,
        "endpoint_url": profile.endpoint_url,
        "has_credentials": profile.credentials_ciphertext is not None,
        "is_active": profile.is_active,
        "created_at": profile.created_at.isoformat() if profile.created_at else None,
    }


def _describe_env(target: StorageTarget) -> dict[str, Any]:
    return {
        "id": None,
        "backend": target.backend,
        "label": "Environment (.env)",
        "bucket": target.bucket,
        "region": target.region,
        "endpoint_url": target.endpoint_url,
        "has_credentials": bool(target.access_key_id and target.secret_access_key),
        "is_active": True,
        "created_at": None,
    }


async def get_storage_settings(db: AsyncSession) -> dict[str, Any]:
    profile = await _active_profile(db)
    if profile is None:
        active = _describe_env(env_target())
        source = "environment"
    else:
        active = _describe(profile)
        source = "database"
    history = (
        await db.execute(
            select(StorageProfile).order_by(StorageProfile.created_at.desc()).limit(10)
        )
    ).scalars().all()
    return {
        "source": source,
        "active": active,
        "history": [_describe(item) for item in history],
        "secret_key_configured": bool(get_settings().storage_secret_key),
    }


def _clean_endpoint(endpoint_url: str | None) -> str | None:
    value = (endpoint_url or "").strip()
    if not value:
        return None
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValidationError("Endpoint URL harus diawali http:// atau https://")
    return value.rstrip("/")


def require_shared_storage(backend, endpoint):
    parsed = urlparse((endpoint or "").strip())
    if backend != "s3" or (endpoint and (parsed.scheme != "https" or not parsed.hostname)):
        raise ValidationError("Gunakan penyimpanan S3 bersama dengan HTTPS untuk dua server.")


async def save_storage_profile(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    backend: str,
    label: str | None,
    bucket: str | None,
    region: str | None,
    endpoint_url: str | None,
    access_key_id: str | None,
    secret_access_key: str | None,
    request: Request | None = None,
) -> StorageProfile:
    if get_settings().cluster_node:
        require_shared_storage(backend, endpoint_url)
    if backend not in STORAGE_BACKENDS:
        raise ValidationError("Backend storage tidak dikenal")
    current = await _active_profile(db)
    profile_id = uuid.uuid4()
    profile = StorageProfile(
        id=profile_id,
        backend=backend,
        label=(label or "").strip() or ("Lokal server" if backend == "local" else "S3-compatible"),
        is_active=True,
        created_by_user_id=ctx.user.id,
    )
    if backend == "s3":
        bucket_name = (bucket or "").strip()
        if not bucket_name:
            raise ValidationError("Nama bucket wajib diisi")
        profile.bucket = bucket_name
        profile.region = (region or "").strip() or None
        profile.endpoint_url = _clean_endpoint(endpoint_url)
        access_value = (access_key_id or "").strip()
        secret_value = (secret_access_key or "").strip()
        if access_value and secret_value:
            profile.credentials_ciphertext, profile.credentials_nonce = encrypt_credentials(
                profile_id, access_value, secret_value
            )
        elif current is not None and current.backend == "s3" and current.credentials_ciphertext:
            # Keep the saved secret when the form is submitted without retyping it.
            kept_access, kept_secret = decrypt_credentials(
                current.id, current.credentials_ciphertext, current.credentials_nonce
            )
            profile.credentials_ciphertext, profile.credentials_nonce = encrypt_credentials(
                profile_id, kept_access, kept_secret
            )
        else:
            raise ValidationError("Access key dan secret access key wajib diisi")

    from app.services.independent_review import require_review
    await require_review(db, ctx, "Konfigurasi penyimpanan", "storage",
                         [current.id if current else None, backend, label, bucket, region, endpoint_url,
                          access_key_id, secret_access_key], backend, global_only=True)
    if current is not None:
        current.is_active = False
        await db.flush()
    db.add(profile)
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="storage_profile.activated",
        resource_type="storage_profile",
        resource_id=profile.id,
        after={
            "backend": profile.backend,
            "label": profile.label,
            "bucket": profile.bucket,
            "region": profile.region,
            "endpoint_url": profile.endpoint_url,
            "has_credentials": profile.credentials_ciphertext is not None,
        },
        request=request,
    )
    return profile


def _run_connection_check(target: StorageTarget) -> None:
    key = f"_connection_checks/{uuid.uuid4()}.txt"
    payload = b"smart-attendance storage connection check"
    if target.backend == "local":
        path = Path(get_settings().attendance_evidence_local_dir) / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(payload)
        try:
            if path.read_bytes() != payload:
                raise RuntimeError("local read-back mismatch")
        finally:
            path.unlink(missing_ok=True)
        return
    if not target.bucket:
        raise ValidationError("Nama bucket wajib diisi")
    client = build_s3_client(target)
    client.put_object(Bucket=target.bucket, Key=key, Body=payload, ContentType="text/plain")
    try:
        body = client.get_object(Bucket=target.bucket, Key=key)["Body"].read()
        if body != payload:
            raise RuntimeError("s3 read-back mismatch")
    finally:
        client.delete_object(Bucket=target.bucket, Key=key)


async def check_storage_target(target: StorageTarget) -> dict[str, Any]:
    try:
        await asyncio.to_thread(_run_connection_check, target)
    except Exception:
        logger.exception("Storage connection check failed", extra={"backend": target.backend})
        return {
            "ok": False,
            "message": "Koneksi gagal. Periksa endpoint, bucket, region, dan izin access key.",
        }
    return {"ok": True, "message": "Koneksi, tulis, baca, dan hapus berhasil."}
