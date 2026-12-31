"""Attendance audit trail writing with strict evidence redaction."""

from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_config import request_id_ctx
from app.models.entities import AttendanceAuditLog
from app.services.audit_service import redact

_ADDITIONAL_SENSITIVE_FRAGMENTS = (
    "latitude", "longitude", "coord", "geolocation", "geolocation_point",
    "gps", "location", "location_data", "bearing", "altitude",
)


def _is_sensitive_key(key: Any) -> bool:
    lowered = str(key).lower()
    return any(fragment in lowered for fragment in _ADDITIONAL_SENSITIVE_FRAGMENTS)


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: ("[REDACTED]" if _is_sensitive_key(key) else _clean(item))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, tuple):
        return [_clean(item) for item in value]
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "[REDACTED]"
    return value


def _safe_data(data: dict | None) -> dict | None:
    if data is None:
        return None
    return _clean(redact(data))


async def log_attendance_audit(
    db: AsyncSession,
    *,
    organization_id: UUID,
    action: str,
    decision: str = "info",
    actor_user_id: UUID | None = None,
    employee_id: UUID | None = None,
    attendance_record_id: UUID | None = None,
    before: dict | None = None,
    after: dict | None = None,
    metadata: dict | None = None,
) -> AttendanceAuditLog:
    """Persist an auditable attendance decision without storing raw evidence."""
    entry = AttendanceAuditLog(
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        employee_id=employee_id,
        attendance_record_id=attendance_record_id,
        action=action,
        decision=decision,
        before_data=_safe_data(before),
        after_data=_safe_data(after),
        metadata_json={**_clean(redact(metadata or {})), "category": "business",
                       "request_id": request_id_ctx.get() or None},
    )
    db.add(entry)
    await db.flush()
    return entry
