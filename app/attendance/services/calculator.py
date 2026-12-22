"""Pure, deterministic attendance calculations.

All arithmetic is performed on UTC-aware datetimes with whole-minute floor division.
The module has no database access and never consults server local time.
"""

from datetime import datetime, timedelta, timezone
from typing import Any

from app.attendance.contracts import CalculationResult, WorkWindow

_MAX_DAILY_MINUTES = 1440

_REASON_CODES = {
    "holiday": "holiday",
    "approved_leave": "approved_leave",
    "rest_day": "rest_day",
}

_REJECTION_KEYS: dict[str, tuple[str, ...]] = {
    "holiday": (
        "block_holiday_work", "reject_holiday_work", "reject_holiday",
        "holiday_work_not_allowed",
    ),
    "rest_day": (
        "block_rest_day_work", "reject_rest_day_work", "reject_rest_day",
        "rest_day_work_not_allowed",
    ),
    "approved_leave": (
        "block_approved_leave_work", "reject_approved_leave_work",
        "reject_approved_leave", "leave_work_not_allowed",
    ),
}
_GENERAL_REJECTION_KEYS = (
    "reject_non_work_days", "block_non_work_days", "reject_non_work_day",
    "block_non_work_day", "non_work_day_rejected",
)
_ALLOWANCE_KEYS = {
    "holiday": ("allow_holiday_work",),
    "rest_day": ("allow_rest_day_work", "allow_weekend_work"),
    "approved_leave": ("allow_leave_work", "allow_approved_leave_work"),
}


def _utc(value: datetime | None) -> datetime | None:
    """Interpret a naive timestamp as UTC and leave aware timestamps unchanged."""
    if value is None:
        return None
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _minutes(delta: timedelta) -> int:
    """Whole minutes by floor, never negative."""
    return max(0, int(delta.total_seconds() // 60))


def _int_value(policy: dict[str, Any] | None, *names: str) -> int | None:
    if not policy:
        return None
    for name in names:
        if name in policy and policy[name] is not None:
            try:
                return int(policy[name])
            except (TypeError, ValueError):
                return None
    return None


def _bool_value(policy: dict[str, Any] | None, name: str) -> bool:
    if not policy or name not in policy or policy[name] is None:
        return False
    value = policy[name]
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


def _is_rejection_reason(reason: str | None, policy: dict[str, Any] | None) -> bool:
    if reason is None or not policy:
        return False
    if any(_bool_value(policy, key) for key in _GENERAL_REJECTION_KEYS):
        return True
    if any(_bool_value(policy, key) for key in _REJECTION_KEYS.get(reason, ())):
        return True
    if any(name in policy and policy[name] is False for name in _ALLOWANCE_KEYS.get(reason, ())):
        return True
    action = policy.get("non_work_day_action")
    return isinstance(action, str) and action.strip().lower() in {"reject", "rejected"}


def _resolve_grace(window: WorkWindow, policy: dict[str, Any] | None) -> int:
    """Prefer an explicit policy override, then the resolved schedule value."""
    explicit = _int_value(policy, "grace_minutes")
    if explicit is not None and explicit > 0:
        return explicit
    schedule_grace = max(0, window.grace_minutes or 0)
    if schedule_grace > 0:
        return schedule_grace
    return max(0, _int_value(policy, "grace_period_minutes") or 0)


def work_target_minutes(window: WorkWindow, non_work_reason: str | None) -> int | None:
    if not window.is_working_day or non_work_reason:
        return None
    if window.required_minutes > 0:
        return window.required_minutes
    if window.kind != "flexible" and window.scheduled_start and window.scheduled_end:
        return max(0, _minutes(window.scheduled_end - window.scheduled_start) - window.break_minutes) or None
    return None


def _sum_breaks(
    breaks: list[tuple[datetime, datetime]] | None,
    policy: dict[str, Any] | None,
) -> int:
    total = 0
    for start, end in breaks or ():
        if start is None or end is None:  # open/incomplete breaks are not counted
            continue
        started, finished = _utc(start), _utc(end)
        if started is not None and finished is not None:
            total += _minutes(finished - started)
    maximum = _int_value(policy, "maximum_break_minutes")
    if maximum is not None:
        total = min(total, max(0, maximum))
    return total


def calculate(
    window: WorkWindow,
    *,
    check_in: datetime | None,
    check_out: datetime | None,
    breaks: list[tuple[datetime, datetime]] | None = None,
    policy: dict[str, Any] | None = None,
    non_work_reason: str | None = None,
) -> CalculationResult:
    """Calculate attendance minutes and status from resolved evidence.

    No database access, I/O, or wall-clock reads occur here; identical inputs always
    produce an identical result.
    """
    check_in_utc = _utc(check_in)
    check_out_utc = _utc(check_out)

    reason = non_work_reason or window.non_work_reason
    if reason is None and not window.is_working_day:
        reason = "rest_day"
    non_working = (not window.is_working_day) or reason is not None

    scheduled_start = _utc(window.scheduled_start)
    scheduled_end = _utc(window.scheduled_end)
    core_start = _utc(window.core_start)
    core_end = _utc(window.core_end)
    grace = _resolve_grace(window, policy)

    break_minutes = _sum_breaks(breaks, policy)
    elapsed = _minutes(check_out_utc - check_in_utc) if check_in_utc and check_out_utc else 0
    actual_work_minutes = max(0, elapsed - break_minutes)

    late_minutes = 0
    early_departure_minutes = 0
    overtime_minutes = 0
    if not non_working:
        late_anchor = core_start if window.kind == "flexible" else scheduled_start
        if window.kind == "flexible" and late_anchor is None:
            late_anchor = scheduled_start
        if check_in_utc is not None and late_anchor is not None:
            late_minutes = _minutes(
                check_in_utc - late_anchor - timedelta(minutes=grace)
            )

        if check_out_utc is not None:
            if window.kind == "flexible":
                required = max(0, window.required_minutes)
                core_compliant = (
                    (core_end is not None and check_out_utc >= core_end)
                    or (required > 0 and actual_work_minutes >= required)
                    or (required == 0 and core_end is None)
                )
                if not core_compliant:
                    early_departure_minutes = min(
                        _MAX_DAILY_MINUTES, max(0, required - actual_work_minutes)
                    )
            elif scheduled_end is not None:
                early_departure_minutes = min(
                    _MAX_DAILY_MINUTES,
                    _minutes(scheduled_end - timedelta(minutes=grace) - check_out_utc),
                )

        if _bool_value(policy, "overtime_enabled") and check_out_utc is not None:
            minimum = max(0, _int_value(policy, "overtime_minimum_minutes") or 0)
            if window.kind == "flexible":
                overtime_minutes = max(
                    0, actual_work_minutes - max(0, window.required_minutes) - minimum
                )
            elif scheduled_end is not None:
                overtime_minutes = _minutes(
                    check_out_utc - scheduled_end - timedelta(minutes=minimum)
                )
            maximum_daily = _int_value(policy, "maximum_daily_work_minutes")
            if maximum_daily is not None and maximum_daily > 0:
                overtime_minutes = min(
                    overtime_minutes, max(0, maximum_daily - max(0, window.required_minutes))
                )
            overtime_minutes = min(overtime_minutes, actual_work_minutes)

    codes: list[str] = []
    if reason is not None:
        codes.append(_REASON_CODES.get(reason, "schedule_mismatch"))

    rejected = _is_rejection_reason(reason, policy)
    unassigned = window.schedule_id is None and window.shift_id is None
    mismatch = not any(
        (
            scheduled_start, scheduled_end, core_start, core_end,
            _utc(window.window_start), _utc(window.window_end),
        )
    )

    if check_in_utc is None:
        codes.append("missing_check_in")
    if check_out_utc is None:
        codes.append("missing_check_out")
    if not non_working and unassigned:
        codes.append("unassigned_shift")
    if not non_working and mismatch:
        codes.append("schedule_mismatch")
    if late_minutes > 0:
        codes.append("late_arrival")
    if early_departure_minutes > 0:
        codes.append("early_departure")
    if overtime_minutes > 0:
        codes.append("overtime")
    exception_codes = tuple(dict.fromkeys(codes))

    if rejected:
        status = "rejected"
    elif non_working or check_in_utc is None or check_out_utc is None:
        status = "pending_review"
    elif not non_working and (unassigned or mismatch):
        status = "pending_review"
    elif late_minutes > 0:
        status = "late"
    else:
        status = "present"

    return CalculationResult(
        scheduled_start=scheduled_start,
        scheduled_end=scheduled_end,
        actual_check_in=check_in_utc,
        actual_check_out=check_out_utc,
        late_minutes=late_minutes,
        early_departure_minutes=early_departure_minutes,
        break_minutes=break_minutes,
        actual_work_minutes=actual_work_minutes,
        overtime_minutes=overtime_minutes,
        attendance_status=status,
        exception_codes=exception_codes,
        applied_grace_minutes=grace if not non_working and window.kind != "flexible" else None,
    )
