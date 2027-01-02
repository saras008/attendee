import asyncio
import base64
import hashlib
import logging
import os
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from PIL import Image, ImageDraw, ImageFont, ImageOps
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.backups.receipts import required
from app.core.config import get_settings
from app.core.exceptions import (
    ForbiddenError,
    NotFoundError,
    StorageUnavailableError,
    ValidationError,
)
from app.core.timezones import local_zone
from app.models.entities import (
    AttendanceEvent,
    AttendanceEvidenceArtifact,
    AttendanceRecord,
    Employee,
    Office,
    Organization,
)
from app.permissions.context import TenantContext
from app.services.audit_service import log_audit
from app.services.media_object_keys import server_photo_key, site_date
from app.services.media_references import lock_media_key, media_key_is_referenced
from app.services.photo_formats import PHOTO_FORMATS
from app.services.privacy_holds import held, lock_holds
from app.services.storage_profile_service import (
    StorageTarget,
    build_s3_client,
    get_active_target,
    get_target_for_profile_id,
)

logger = logging.getLogger("smart_attendance.attendance_evidence")


def _now() -> datetime:
    return datetime.now(UTC)


def _decode_frame(frame: str) -> bytes:
    if "," in frame:
        frame = frame.split(",", 1)[1]
    return base64.b64decode(frame, validate=False)


def render_watermarked_selfie(*, frame_b64: str, watermark_lines: list[str],
                              organization_name: str = "", logo: str | None = None) -> bytes:
    with Image.open(BytesIO(_decode_frame(frame_b64)), formats=PHOTO_FORMATS) as img:
        image = ImageOps.exif_transpose(img).convert("RGB")
        image.thumbnail((1920, 1920), Image.Resampling.LANCZOS)
        image.info.clear()
        draw = ImageDraw.Draw(image, "RGBA")
        width, height = image.size
        size = max(6, min(width // 28, height // 30))
        pad = max(2, size // 2)
        font = ImageFont.load_default(size=size)

        def wrap(text):
            line = ""
            for char in " ".join(text.split()):
                if line and font.getlength(line + char) > width - pad * 2:
                    yield line
                    line = ""
                line += char
            if line:
                yield line

        def block(lines, top):
            rows = [row for line in lines for row in wrap(line)]
            if not rows:
                return
            step = int(size * 1.35)
            h = step * len(rows) + 2 * pad
            y = 0 if top else height - h
            x = max(0, width - max(font.getlength(r) for r in rows) - 2 * pad) if top else 0
            draw.rectangle((x, y, width, y + h), fill=(0, 0, 0, 159))
            for i, row in enumerate(rows):
                draw.text((x + pad, y + pad + i * step), row, fill="white", font=font)

        block([organization_name], True)
        block(watermark_lines, False)
        out = BytesIO()
        image.save(out, format="JPEG", quality=85)
        return out.getvalue()


def _local_path(storage_key: str) -> Path:
    settings = get_settings()
    return Path(settings.attendance_evidence_local_dir) / storage_key


def _evidence_retention_days(organization: Organization, fallback_days: int) -> int:
    days = (
        organization.selfie_retention_days
        if organization.selfie_retention_configured
        else fallback_days
    )
    if days is None or days <= 0:
        raise ValidationError("A positive selfie retention period must be configured")
    return min(days, fallback_days)


_client_lock = Lock()


@lru_cache(maxsize=4)
def _r2_upload_client(target: StorageTarget):
    # boto3 client construction uses a shared session. Reuse its HTTP pool per profile.
    with _client_lock:
        return build_s3_client(target)


def _replace_local_photo(path: Path, data: bytes) -> None:
    # Never truncate a complete proof if a retry loses disk space mid-write.
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete_on_close=False) as staging:
        staging.write(data)
        staging.flush()
        os.fsync(staging.fileno())
        staging.close()
        Path(staging.name).replace(path)


def _upload_client(target: StorageTarget, *, verify: bool):
    host = urlsplit(target.endpoint_url or "").hostname or ""
    if host.endswith(".r2.cloudflarestorage.com"):
        return _r2_upload_client(target)
    client = build_s3_client(target)
    # Durable receipt stores are provisioned independently. Do not attempt
    # bucket creation when an endpoint is unavailable or denies access.
    if not verify and get_settings().app_env in {"development", "test"}:
        from botocore.exceptions import ClientError

        try:
            client.head_bucket(Bucket=target.bucket)
        except ClientError as exc:
            response = exc.response
            if response.get("ResponseMetadata", {}).get("HTTPStatusCode") == 404:
                args = {"Bucket": target.bucket}
                if target.region and target.region != "us-east-1":
                    args["CreateBucketConfiguration"] = {"LocationConstraint": target.region}
                try:
                    client.create_bucket(**args)
                except ClientError as created:
                    if created.response.get("Error", {}).get("Code") != "BucketAlreadyOwnedByYou":
                        raise
    return client


def _put_storage(*, target: StorageTarget, storage_key: str, image_bytes: bytes, content_type: str) -> str:
    verify = required(get_settings())
    if verify and target.backend != "s3":
        raise StorageUnavailableError("Penyimpanan bukti independen belum tersedia.")
    if target.backend == "local":
        try:
            _replace_local_photo(_local_path(storage_key), image_bytes)
        except OSError as exc:
            raise StorageUnavailableError("Penyimpanan bukti lokal belum tersedia.") from exc
        return "local"
    if target.backend == "s3":
        bucket = target.bucket
        if not bucket:
            raise ValidationError("Nama bucket storage wajib diisi untuk backend s3")
        put_args = {
            "Bucket": bucket,
            "Key": storage_key,
            "Body": image_bytes,
            "ContentType": content_type,
        }
        # Some S3-compatible stores ignore/deny SSE header; make it optional by not forcing it.
        try:
            client = _upload_client(target, verify=verify)
            client.put_object(**put_args)
            if verify:
                body = client.get_object(Bucket=bucket, Key=storage_key)["Body"]
                try:
                    if body.read(len(image_bytes) + 1) != image_bytes:
                        raise ValueError("integrity")
                finally:
                    body.close()
        except Exception as exc:
            raise StorageUnavailableError("Penyimpanan bukti belum terverifikasi.") from exc
        return "s3"
    raise ValidationError("Unsupported attendance evidence storage backend")


def _delete_storage(target: StorageTarget, artifact: AttendanceEvidenceArtifact) -> None:
    if artifact.storage_backend == "local":
        path = _local_path(artifact.storage_key)
        if path.exists():
            path.unlink()
    elif artifact.storage_backend == "s3" and target.bucket:
        build_s3_client(target).delete_object(Bucket=target.bucket, Key=artifact.storage_key)


def signed_url_for(
    target: StorageTarget | None, backend: str | None, storage_key: str | None
) -> str | None:
    """Create a short-lived read URL for any object stored through a storage profile."""
    if target is None or backend != "s3" or not storage_key or not target.bucket:
        return None
    settings = get_settings()
    ttl = max(60, min(settings.attendance_evidence_signed_url_ttl_seconds, 3600))
    client = build_s3_client(target)
    return client.generate_presigned_url(
        "get_object",
        Params={"Bucket": target.bucket, "Key": storage_key},
        ExpiresIn=ttl,
    )


def put_storage_bytes(
    target: StorageTarget, *, storage_key: str, data: bytes, content_type: str
) -> str:
    """Persist an image/photo to the active storage profile and return the backend name."""
    return _put_storage(
        target=target, storage_key=storage_key, image_bytes=data, content_type=content_type
    )


def create_signed_evidence_url(target: StorageTarget, artifact: AttendanceEvidenceArtifact) -> str | None:
    return signed_url_for(target, artifact.storage_backend, artifact.storage_key)


async def create_attendance_evidence(
    db: AsyncSession,
    *,
    organization_id: UUID,
    employee: Employee,
    office: Office | None,
    attendance_record_id: UUID | None,
    attendance_event_id: UUID | None,
    event_type: str,
    frame_b64: str | None,
    latitude: float | None,
    longitude: float | None,
    gps_accuracy_meters: float | None,
    captured_at: datetime,
    server_received_at: datetime,
    proof_id: str | None = None,
) -> AttendanceEvidenceArtifact | None:
    settings = get_settings()
    if not settings.attendance_evidence_enabled or not frame_b64:
        return None

    organization = await db.get(Organization, organization_id)
    if organization is None:
        raise ValidationError("Attendance evidence organization was not found")
    retention_days = _evidence_retention_days(
        organization, settings.attendance_evidence_retention_days
    )

    artifact_type = "clock_in_selfie" if event_type == "check_in" else "clock_out_selfie"
    watermark = {
        "server_timestamp": server_received_at.isoformat(),
        "latitude": latitude,
        "longitude": longitude,
        "gps_accuracy_meters": gps_accuracy_meters,
        "office_name": office.name if office else None,
        "employee_name": employee.full_name,
        "event_type": event_type,
    }
    policy = getattr(organization, "photo_policy", None) or {}
    retention_days = min(61, retention_days, policy.get("server_days", 90))
    local = captured_at.astimezone(local_zone(office.timezone if office else organization.timezone))
    proof_id = proof_id or str(attendance_event_id or attendance_record_id)
    watermark.update(proof_id=proof_id, captured_at=local.isoformat())
    gps = "GPS tidak tersedia"
    if latitude is not None and longitude is not None:
        gps = f"Lat {latitude:.6f} | Long {longitude:.6f}"
        if policy.get("accuracy", True) and gps_accuracy_meters is not None:
            gps += f" | ±{gps_accuracy_meters:.0f} m"
    lines = [
        employee.full_name, office.name if office else "Lokasi penugasan tidak tersedia",
        gps, local.strftime("%d-%m-%Y %H:%M:%S %Z"),
        "ABSEN MASUK" if event_type == "check_in" else "ABSEN PULANG",
        f"ID {proof_id}",
    ]
    try:
        image_bytes = await asyncio.to_thread(
            render_watermarked_selfie,
            frame_b64=frame_b64, watermark_lines=lines,
            logo=policy.get("logo"), organization_name=organization.name if policy.get("organization", True) else "",
        )
    except (ValueError, OSError, Image.DecompressionBombError) as exc:
        raise ValidationError("Bukti swafoto tidak valid.", code="attendance_invalid_selfie") from exc
    sha = hashlib.sha256(image_bytes).hexdigest()
    now = _now()
    retention_expires_at = now + timedelta(days=retention_days)
    suffix = str(attendance_event_id or attendance_record_id or int(now.timestamp()))
    storage_key = server_photo_key(
        organization_id, "attendance", site_date(captured_at, office.timezone if office else organization.timezone),
        identity=(str(employee.id), artifact_type, suffix),
    )
    target = await get_active_target(db)
    backend = await asyncio.to_thread(
        _put_storage, target=target, storage_key=storage_key, image_bytes=image_bytes,
        content_type="image/jpeg",
    )

    artifact = AttendanceEvidenceArtifact(
        organization_id=organization_id,
        employee_id=employee.id,
        attendance_record_id=attendance_record_id,
        attendance_event_id=attendance_event_id,
        artifact_type=artifact_type,
        storage_backend=backend,
        storage_profile_id=target.profile_id,
        storage_key=storage_key,
        content_type="image/jpeg",
        byte_size=len(image_bytes),
        sha256=sha,
        captured_at=captured_at,
        server_received_at=server_received_at,
        latitude=latitude,
        longitude=longitude,
        gps_accuracy_meters=gps_accuracy_meters,
        office_name_snapshot=office.name if office else None,
        post_name_snapshot=None,
        watermark_json=watermark,
        retention_expires_at=retention_expires_at,
    )
    db.add(artifact)
    await db.flush()
    await log_audit(
        db,
        ctx=None,
        action="attendance.evidence_created",
        resource_type="attendance_evidence",
        resource_id=artifact.id,
        organization_id=organization_id,
        actor_id=employee.user_id,
        after={"artifact_type": artifact_type, "storage_backend": backend, "byte_size": len(image_bytes)},
    )
    return artifact


async def _can_access_evidence(
    db: AsyncSession, ctx: TenantContext, artifact: AttendanceEvidenceArtifact
) -> bool:
    settings = get_settings()
    allowed_roles = {r.strip() for r in settings.attendance_evidence_access_roles.split(",") if r.strip()}
    if not (ctx.roles & allowed_roles):
        return False
    if not ctx.can_access_organization(artifact.organization_id):
        return False
    if ctx.is_super_admin or "hr_admin" in ctx.roles or ctx.is_auditor:
        return True

    record_id = artifact.attendance_record_id
    if record_id is None and artifact.attendance_event_id is not None:
        record_id = await db.scalar(
            select(AttendanceEvent.attendance_record_id).where(
                AttendanceEvent.id == artifact.attendance_event_id,
                AttendanceEvent.organization_id == artifact.organization_id,
                AttendanceEvent.employee_id == artifact.employee_id,
            )
        )
    if record_id is None:
        return False

    office_id = await db.scalar(
        select(AttendanceRecord.office_id).where(
            AttendanceRecord.id == record_id,
            AttendanceRecord.organization_id == artifact.organization_id,
            AttendanceRecord.employee_id == artifact.employee_id,
        )
    )
    if office_id is None:
        return False
    return ctx.can_access_office(artifact.organization_id, office_id)


async def get_event_evidence(db: AsyncSession, *, organization_id: UUID, event_id: UUID) -> AttendanceEvidenceArtifact | None:
    return await db.scalar(
        select(AttendanceEvidenceArtifact).where(
            AttendanceEvidenceArtifact.organization_id == organization_id,
            AttendanceEvidenceArtifact.attendance_event_id == event_id,
        ).order_by(AttendanceEvidenceArtifact.created_at.desc())
    )


async def get_record_evidence_artifacts(db: AsyncSession, *, record_id: UUID) -> list[AttendanceEvidenceArtifact]:
    return list((await db.scalars(
        select(AttendanceEvidenceArtifact)
        .where(AttendanceEvidenceArtifact.attendance_record_id == record_id)
        .order_by(AttendanceEvidenceArtifact.captured_at.asc())
    )).all())


async def get_evidence_artifact(
    db: AsyncSession, ctx: TenantContext, artifact_id: UUID
) -> AttendanceEvidenceArtifact:
    statement = select(AttendanceEvidenceArtifact).where(
        AttendanceEvidenceArtifact.id == artifact_id
    )
    if not ctx.is_super_admin:
        statement = statement.where(
            AttendanceEvidenceArtifact.organization_id.in_(ctx.organization_ids)
        )
    artifact = await db.scalar(statement)
    if artifact is None:
        raise NotFoundError("Attendance evidence not found")
    return artifact


async def resolve_evidence_access(
    db: AsyncSession,
    ctx: TenantContext,
    artifact: AttendanceEvidenceArtifact,
    *,
    request=None,
) -> dict[str, Any]:
    if not await _can_access_evidence(db, ctx, artifact):
        raise ForbiddenError("Evidence access is not allowed")
    if artifact.retention_expires_at and artifact.retention_expires_at <= _now():
        raise NotFoundError("Attendance evidence has expired")

    target = await get_target_for_profile_id(db, artifact.storage_profile_id)
    download_url = create_signed_evidence_url(target, artifact)
    await log_audit(
        db,
        ctx,
        action="attendance.evidence_accessed",
        resource_type="attendance_evidence",
        resource_id=artifact.id,
        organization_id=artifact.organization_id,
        after={"storage_backend": artifact.storage_backend, "signed_url": bool(download_url)},
        request=request,
    )
    return {
        "evidence": artifact,
        "download_url": download_url,
        "download_path": None if artifact.storage_backend == "s3" else artifact.storage_key,
    }


async def prune_expired_evidence(db: AsyncSession, *, limit: int = 200) -> dict[str, int]:
    now = _now()
    await lock_holds(db)
    protected = held(AttendanceEvidenceArtifact.organization_id, AttendanceEvidenceArtifact.employee_id)
    expired = AttendanceEvidenceArtifact.retention_expires_at <= now
    retained = await db.scalar(select(func.count(AttendanceEvidenceArtifact.id)).where(expired, protected))
    artifacts = list((await db.scalars(
        select(AttendanceEvidenceArtifact)
        .where(expired, ~protected)
        .order_by(AttendanceEvidenceArtifact.retention_expires_at.asc())
        .limit(limit).with_for_update(skip_locked=True)
    )).all())
    deleted = failed = shared = 0
    for artifact in artifacts:
        key = artifact.storage_key
        await lock_media_key(db, key)
        if await media_key_is_referenced(db, key, exclude_artifact_id=artifact.id):
            shared += 1
        else:
            try:
                target = await get_target_for_profile_id(db, artifact.storage_profile_id)
                if target.backend != artifact.storage_backend or target.backend not in ("local", "s3"):
                    raise ValueError("Invalid storage backend")
                if target.backend == "s3" and not target.bucket:
                    raise ValueError("Missing bucket")
                if target.backend == "local":
                    root = Path(get_settings().attendance_evidence_local_dir).resolve()
                    path = _local_path(key).resolve()
                    if not path.is_relative_to(root) or path == root:
                        raise ValueError("Invalid evidence path")
                if artifact.artifact_type in ("clock_in_selfie", "clock_out_selfie"):
                    from app.phase6.photos.storage import remove
                    await asyncio.to_thread(remove, target, key + ".preview.jpg")
                await asyncio.to_thread(_delete_storage, target, artifact)
            except Exception:
                failed += 1
                logger.error("Evidence cleanup failed", extra={"artifact_id": str(artifact.id)})
                await log_audit(db, None, action="media.cleanup_failed", resource_type="attendance_evidence",
                                resource_id=artifact.id, organization_id=artifact.organization_id)
                continue
        await log_audit(db, None, action="media.photo_expired", resource_type="attendance_evidence",
                        resource_id=artifact.id, organization_id=artifact.organization_id)
        await db.delete(artifact)
        await db.flush()
        deleted += 1
    return {"held": retained, "scanned": len(artifacts), "deleted": deleted, "failed": failed, "shared": shared}
