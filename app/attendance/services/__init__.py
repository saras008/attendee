"""Core attendance services.

Modules are importable directly (for example
``app.attendance.services.calculator``); the commonly used entry points are also
re-exported here for convenience.
"""

from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.calculator import calculate
from app.attendance.services.clock import Clock, SystemClock, get_clock
from app.attendance.services.geofence import validate_geofence
from app.attendance.services.policy import (
    policy_values,
    resolve_policy,
    snapshot_policy,
)
from app.attendance.services.calendar import non_work_reason

__all__ = [
    "Clock",
    "SystemClock",
    "get_clock",
    "calculate",
    "validate_geofence",
    "resolve_policy",
    "snapshot_policy",
    "policy_values",
    "non_work_reason",
    "log_attendance_audit",
]
