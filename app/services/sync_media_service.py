"""Verify direct-to-R2 uploads before committing their metadata.

A presigned URL only proves the client could upload. The commit step must still
check that the object exists under the caller's tenant prefix and that its size
matches what the client declared.
"""

import asyncio
import base64
import logging
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, StorageUnavailableError, ValidationError
from app.services.media_references import lock_media_key
from app.services.media_object_keys import key_prefix, object_key as photo_object_key
from app.services.storage_profile_service import build_s3_client, get_target_for_profile_id

logger = logging.getLogger("smart_attendance.direct_upload")


def _read_object(client, *, bucket: str, object_key: str) -> bytes:
    response = client.get_object(Bucket=bucket, Key=object_key)
    return response["Body"].read()


def _storage_error(action: str, exc: Exception) -> AppError:
    response = getattr(exc, "response", None)
    status = (
        response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if isinstance(response, dict)
        else None
    )
    code = response.get("Error", {}).get("Code") if isinstance(response, dict) else None
    if status == 404 or str(code).lower() in {"404", "nosuchkey", "notfound"}:
        return ValidationError(f"Uploaded object was not found during {action}")
    logger.warning(
        "Direct upload storage %s failed",
        action,
        extra={"status": status, "code": code},
    )
    return StorageUnavailableError(
        "Object storage is temporarily unavailable; retry the synchronization"
    )


async def verify_direct_upload(
    db: AsyncSession,
    *,
    organization_id: UUID,
    category: str,
    event_uuid: UUID,
    captured_date: date,
    object_key: str,
    storage_profile_id: UUID,
    byte_size: int,
    operational_date: date | None = None,
) -> dict:
    legacy_prefix = f"tenants/{organization_id}/{category}/"
    prefix = key_prefix(organization_id, category)
    if not object_key.startswith((prefix, legacy_prefix)):
        raise ValidationError("Object key is outside the caller's tenant")
    legacy_key = f"{legacy_prefix}{captured_date:%Y/%m/%d}/{event_uuid}.jpg"
    allowed_keys = {legacy_key, photo_object_key(organization_id, category, captured_date, event_uuid)}
    if operational_date:
        allowed_keys.add(photo_object_key(organization_id, category, operational_date, event_uuid))
        allowed_keys.add(f"{legacy_prefix}{operational_date:%Y/%m/%d}/{event_uuid}.jpg")
    if object_key not in allowed_keys:
        raise ValidationError("Object key does not match the event")

    target = await get_target_for_profile_id(db, storage_profile_id)
    if target.backend != "s3" or not target.bucket:
        raise ValidationError("Direct upload object is not in S3 storage")
    await lock_media_key(db, object_key)
    try:
        head = await asyncio.to_thread(
            build_s3_client(target).head_object,
            Bucket=target.bucket,
            Key=object_key,
        )
    except Exception as exc:
        raise _storage_error("head", exc) from exc
    if int(head.get("ContentLength", 0)) != byte_size:
        raise ValidationError("Uploaded object size does not match the declaration")
    if head.get("ContentType") != "image/jpeg":
        raise ValidationError("Uploaded object content type is invalid")
    return {
        "backend": "s3",
        "storage_profile_id": str(storage_profile_id),
        "storage_key": object_key,
        "byte_size": byte_size,
    }


async def load_direct_upload(
    db: AsyncSession,
    *,
    organization_id: UUID,
    category: str,
    event_uuid: UUID,
    captured_date: date,
    object_key: str,
    storage_profile_id: UUID,
    byte_size: int,
    operational_date: date | None = None,
) -> bytes:
    await verify_direct_upload(
        db,
        organization_id=organization_id,
        category=category,
        event_uuid=event_uuid,
        captured_date=captured_date,
        object_key=object_key,
        storage_profile_id=storage_profile_id,
        byte_size=byte_size,
        operational_date=operational_date,
    )
    target = await get_target_for_profile_id(db, storage_profile_id)
    if target.backend != "s3" or not target.bucket:
        raise ValidationError("Direct upload object is not in S3 storage")
    try:
        body = await asyncio.to_thread(
            _read_object,
            build_s3_client(target),
            bucket=target.bucket,
            object_key=object_key,
        )
    except Exception as exc:
        raise _storage_error("read", exc) from exc
    if len(body) != byte_size:
        raise ValidationError("Uploaded object size does not match the declaration")
    return body


def as_base64_jpeg(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")
