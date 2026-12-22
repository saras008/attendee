"""Injectable clock for deterministic server-side time handling."""

from datetime import datetime, timezone
from typing import Protocol


class Clock(Protocol):
    """Source of the current UTC-aware time."""

    def now(self) -> datetime:
        """Return the current time as a UTC-aware datetime."""
        ...


class SystemClock:
    """Clock backed by the system wall clock, always expressed in UTC."""

    def now(self) -> datetime:
        return datetime.now(timezone.utc)


def get_clock() -> Clock:
    """FastAPI dependency returning the production clock."""
    return SystemClock()
