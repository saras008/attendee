"""Shared timezone resolution and local-date helpers.

Operational dates follow the location timezone when one is configured and fall
back to the configured default only when it is missing or invalid.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

DEFAULT_TIMEZONE = "Asia/Jakarta"
DEFAULT_ZONE = ZoneInfo(DEFAULT_TIMEZONE)


def local_zone(name: str | None, fallback: ZoneInfo = DEFAULT_ZONE) -> ZoneInfo:
    if not name:
        return fallback
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        return fallback


def local_now(name: str | None = None) -> datetime:
    return datetime.now(local_zone(name))


def local_today(name: str | None = None) -> date:
    return local_now(name).date()


def local_date(instant: datetime, name: str | None) -> date:
    return instant.astimezone(local_zone(name)).date()


def zone_name(name: str | None) -> str:
    return local_zone(name).key
