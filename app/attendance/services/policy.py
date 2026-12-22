"""Effective-dated attendance policy resolution and immutable snapshots."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import PolicySnapshot
from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.models.entities import AttendancePolicy, Office, Organization

DEFAULT_MAX_GPS_ACCURACY_METERS = 50
DEFAULT_MAX_CLOCK_SKEW_SECONDS = 300
DEFAULT_OFFLINE_WINDOW_MINUTES = 1440


def _setting_int(name: str, default: int) -> int:
    """Read an optional settings value, falling back to the documented default."""
    try:
        settings = get_settings()
    except Exception:  # settings are optional for pure snapshot construction
        return default
    value = getattr(settings, name, None)
    if value is None:
        return default
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _setting_bool(name: str, default: bool = False) -> bool:
    try:
        settings = get_settings()
    except Exception:
        return default
    value = getattr(settings, name, None)
    if value is None:
        return default
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on"}
    return bool(value)


async def resolve_policy(
    db: AsyncSession,
    *,
    organization_id: UUID,
    office_id: UUID,
    on_date: date,
    now: datetime,
) -> AttendancePolicy:
    """Resolve the policy effective on ``on_date``.

    ``now`` is the decision instant supplied by the caller; the effective window is
    evaluated for the workday being processed, so historical decisions keep using
    the policy that was active on that date. Office-specific policies take
    precedence over organization-wide policies.
    """
    active = select(AttendancePolicy).where(
        AttendancePolicy.organization_id == organization_id,
        AttendancePolicy.status == "active",
        AttendancePolicy.effective_from <= on_date,
        AttendancePolicy.effective_until > on_date,
    )
    if office_id is not None:
        office_policy = await db.scalar(
            active.where(AttendancePolicy.office_id == office_id)
            .order_by(
                AttendancePolicy.effective_from.desc(),
                AttendancePolicy.created_at.desc(),
            )
            .limit(1)
        )
        if office_policy is not None:
            return office_policy

    org_policy = await db.scalar(
        active.where(AttendancePolicy.office_id.is_(None))
        .order_by(
            AttendancePolicy.effective_from.desc(),
            AttendancePolicy.created_at.desc(),
        )
        .limit(1)
    )
    if org_policy is None:
        raise ValidationError(
            "No active attendance policy is configured for this organization. "
            "Ask HR to add an attendance policy."
        )
    return org_policy


def policy_values(policy: AttendancePolicy, office: Office | None) -> dict[str, Any]:
    """Return the JSON-safe values to snapshot for a decision."""
    if office is not None and office.geofence_override_enabled:
        radius = int(office.geofence_radius)
    else:
        radius = int(policy.geofence_radius_meters)
    biometric_required = bool(policy.biometric_required) and bool(
        _setting_bool("biometric_enabled", False)
    )

    values: dict[str, Any] = {
        "policy_id": str(policy.id),
        "organization_id": str(policy.organization_id),
        "office_id": str(policy.office_id) if policy.office_id is not None else None,
        "name": policy.name,
        "code": policy.code,
        "status": policy.status,
        "timezone": policy.timezone,
        "effective_from": policy.effective_from.isoformat(),
        "effective_until": policy.effective_until.isoformat(),
        "geofence_required": bool(policy.geofence_required),
        "biometric_required": biometric_required,
        "liveness_required": bool(policy.liveness_required) and biometric_required,
        "geofence_radius_meters": radius,
        "outside_geofence_action": policy.outside_geofence_action or "review",
        "allowed_early_checkin_minutes": int(policy.allowed_early_checkin_minutes),
        "allowed_late_checkin_minutes": int(policy.allowed_late_checkin_minutes),
        "grace_period_minutes": int(policy.grace_period_minutes),
        "allow_offline_submission": bool(policy.allow_offline_submission),
        "require_hr_approval": bool(policy.require_hr_approval),
        "require_supervisor_approval": bool(policy.require_supervisor_approval),
        "overtime_enabled": bool(policy.overtime_enabled),
        "overtime_minimum_minutes": int(policy.overtime_minimum_minutes),
        "maximum_daily_work_minutes": int(policy.maximum_daily_work_minutes),
        "allow_multiple_breaks": bool(policy.allow_multiple_breaks),
        "maximum_break_minutes": int(policy.maximum_break_minutes),
        "max_gps_accuracy_meters": _setting_int(
            "attendance_max_gps_accuracy_meters", DEFAULT_MAX_GPS_ACCURACY_METERS
        ),
        "max_clock_skew_seconds": _setting_int(
            "attendance_max_clock_skew_seconds", DEFAULT_MAX_CLOCK_SKEW_SECONDS
        ),
        "offline_window_minutes": _setting_int(
            "attendance_offline_window_minutes", DEFAULT_OFFLINE_WINDOW_MINUTES
        ),
        "block_holiday_work": _setting_bool("attendance_block_holiday_work"),
        "block_rest_day_work": _setting_bool("attendance_block_rest_day_work"),
        "block_approved_leave_work": _setting_bool("attendance_block_approved_leave_work"),
    }
    return values


async def ensure_default_policy(
    db: AsyncSession, organization_id: UUID
) -> AttendancePolicy | None:
    """Guarantee a usable organization-wide attendance policy exists.

    Called when organizations, offices, or employees are created so a new site
    can always start an attendance session, even before HR configures a
    site-specific policy. An existing active policy always wins.
    """
    today = date.today()
    existing = await db.scalar(
        select(AttendancePolicy)
        .where(
            AttendancePolicy.organization_id == organization_id,
            AttendancePolicy.status == "active",
            AttendancePolicy.effective_from <= today,
            AttendancePolicy.effective_until > today,
        )
        .order_by(
            AttendancePolicy.office_id.is_not(None).desc(),
            AttendancePolicy.effective_from.desc(),
        )
        .limit(1)
    )
    if existing is not None:
        return existing

    organization = await db.get(Organization, organization_id)
    if organization is None or organization.deleted_at is not None:
        return None

    base_code = f"DEFAULT-{organization.code}"[:44]
    code = base_code
    suffix = 1
    while await db.scalar(
        select(AttendancePolicy.id).where(
            AttendancePolicy.organization_id == organization_id,
            AttendancePolicy.code == code,
        )
    ):
        code = f"{base_code}-{suffix}"[:50]
        suffix += 1

    settings = get_settings()
    policy = AttendancePolicy(
        organization_id=organization_id,
        office_id=None,
        name=f"Kebijakan Absensi Default {organization.name}",
        code=code,
        geofence_required=True,
        biometric_required=False,
        liveness_required=False,
        geofence_radius_meters=settings.default_geofence_radius_meters,
        allowed_early_checkin_minutes=120,
        allowed_late_checkin_minutes=120,
        grace_period_minutes=10,
        allow_offline_submission=True,
        require_hr_approval=False,
        require_supervisor_approval=False,
        overtime_enabled=False,
        overtime_minimum_minutes=30,
        maximum_daily_work_minutes=720,
        allow_multiple_breaks=False,
        maximum_break_minutes=60,
        timezone=organization.timezone or "Asia/Jakarta",
        effective_from=today,
        effective_until=today + timedelta(days=365),
        status="active",
    )
    db.add(policy)
    await db.flush()
    return policy


def snapshot_policy(policy: AttendancePolicy, office: Office | None) -> PolicySnapshot:
    """Create the immutable policy snapshot stored with an attendance decision."""
    return PolicySnapshot(
        policy_id=policy.id,
        organization_id=policy.organization_id,
        office_id=policy.office_id,
        values=policy_values(policy, office),
    )
