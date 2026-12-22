"""Operational photo retention. Unconfigured categories keep their evidence."""

from datetime import datetime, timedelta, timezone

from app.core.config import get_settings


def operational_photo_policies() -> dict[str, int | None]:
    settings = get_settings()
    return {
        "cleaning": settings.cleaning_photo_retention_days,
        "patrol": settings.patrol_photo_retention_days,
        "issue": settings.issue_photo_retention_days,
    }


def operational_photo_is_expired(category: str, created_at: datetime, *, now: datetime | None = None) -> bool:
    days = operational_photo_policies()[category]
    return days is not None and created_at + timedelta(days=days) <= (now or datetime.now(timezone.utc))
