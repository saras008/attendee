"""Shared helpers for photos attached to operational records.

Photos are written through the currently active storage profile (local disk or
S3-compatible object storage). Stored metadata keeps the profile id so old
objects remain readable after the active profile changes.
"""

import base64
import hashlib
import io
from pathlib import Path
from uuid import UUID

from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.services.attendance_evidence_service import put_storage_bytes, signed_url_for
from app.services.media_retention import operational_photo_is_expired
from app.services.storage_profile_service import get_active_target, get_target_for_profile_id
from app.models.entities import CleaningActivity


def decode_photo_base64(value: str | None) -> tuple[bytes, str] | None:
    if not value:
        return None
    raw_b64 = value.split(",", 1)[1] if "," in value else value
    try:
        raw = base64.b64decode(raw_b64, validate=False)
    except Exception as exc:
        raise ValidationError("Invalid photo encoding") from exc
    if len(raw) > 2 * 1024 * 1024:
        raise ValidationError("Photo exceeds 2MB limit")
    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or "JPEG").upper()
            width, height = img.size
    except Exception as exc:
        raise ValidationError("Invalid photo image") from exc
    if not 64 <= width <= 2048 or not 64 <= height <= 2048:
        raise ValidationError("Photo dimensions must be between 64 and 2048 px")
    if fmt not in {"JPEG", "JPG", "PNG", "WEBP"}:
        raise ValidationError("Unsupported photo format")
    return raw, f"image/{fmt.lower()}"


async def store_photo(
    db: AsyncSession,
    *,
    storage_key: str,
    data: bytes,
    content_type: str,
) -> dict:
    target = await get_active_target(db)
    backend = put_storage_bytes(
        target, storage_key=storage_key, data=data, content_type=content_type
    )
    return {
        "backend": backend,
        "storage_profile_id": str(target.profile_id) if target.profile_id else None,
        "storage_key": storage_key,
        "content_type": content_type,
        "byte_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def activity_photo_is_expired(activity: CleaningActivity) -> bool:
    photo = activity.payload.get("photo")
    if not isinstance(photo, dict):
        return False
    category = "issue" if activity.activity_type == "issue" else "cleaning"
    return bool(photo.get("expired_at")) or operational_photo_is_expired(category, activity.created_at)


async def activity_photo_url(db: AsyncSession, activity: CleaningActivity) -> str | None:
    photo = (activity.payload or {}).get("photo")
    if not isinstance(photo, dict) or activity_photo_is_expired(activity) or photo.get("backend") != "s3":
        return None
    profile_id = photo.get("storage_profile_id")
    try:
        target = await get_target_for_profile_id(db, UUID(str(profile_id)) if profile_id else None)
    except Exception:
        return None
    return signed_url_for(
        target, photo.get("backend"), photo.get("storage_key")
    )


def local_activity_photo(activity: CleaningActivity) -> tuple[Path, str] | None:
    photo = (activity.payload or {}).get("photo")
    if not isinstance(photo, dict) or activity_photo_is_expired(activity) or photo.get("backend") != "local" or not photo.get("storage_key"):
        return None
    root = Path(get_settings().attendance_evidence_local_dir).resolve()
    path = (root / photo["storage_key"]).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        return None
    mime = photo.get("content_type")
    return path, mime if mime in {"image/jpeg", "image/png", "image/webp"} else "image/jpeg"
