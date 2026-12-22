"""Versioned keys shared by direct uploads and server-stored evidence."""

import json
import re
from datetime import date, datetime, timezone
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.core.exceptions import ValidationError

CATEGORIES = frozenset({"attendance", "patrol", "cleaning", "issue"})
_SERVER_OBJECT_NAMESPACE = UUID("adbf5392-1d34-4efa-883d-0236c9a7ed72")


def key_prefix(organization_id: UUID, category: str) -> str:
    if category not in CATEGORIES:
        raise ValidationError("Unknown media category")
    return f"v2/{category}/{organization_id}/"


def object_key(
    organization_id: UUID, category: str, duty_date: date, object_id: UUID, *, extension: str = "jpg",
) -> str:
    return f"{key_prefix(organization_id, category)}{duty_date:%Y/%m/%d}/{object_id}.{extension}"


def server_photo_key(
    organization_id: UUID, category: str, duty_date: date, *,
    identity: tuple[str, ...], content_type: str = "image/jpeg",
) -> str:
    # Stable for retries, including older clients that use non-UUID idempotency keys.
    object_id = uuid5(_SERVER_OBJECT_NAMESPACE, json.dumps([str(organization_id), category, *identity]))
    extension = {"image/png": "png", "image/webp": "webp"}.get(content_type, "jpg")
    return object_key(organization_id, category, duty_date, object_id, extension=extension)


def site_date(captured_at: datetime, timezone_name: str | None) -> date:
    try:
        zone = ZoneInfo(timezone_name or "Asia/Jakarta")
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("Asia/Jakarta")
    if captured_at.tzinfo is None:
        captured_at = captured_at.replace(tzinfo=timezone.utc)
    return captured_at.astimezone(zone).date()


def is_versioned_photo_key(key: str) -> bool:
    parts = key.split("/")
    if len(parts) != 7 or parts[0] != "v2" or parts[1] not in CATEGORIES:
        return False
    if not re.fullmatch(r"[0-9]{4}/[0-9]{2}/[0-9]{2}", "/".join(parts[3:6])):
        return False
    name, dot, extension = parts[6].rpartition(".")
    if not dot or extension not in {"jpg", "png", "webp"}:
        return False
    try:
        return str(UUID(parts[2])) == parts[2] and str(UUID(name)) == name
    except ValueError:
        return False
