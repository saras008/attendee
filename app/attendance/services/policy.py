"""Effective-dated attendance policy resolution and immutable snapshots."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import PolicySnapshot
from app.driver.policy import driver_policy
from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.core.timezones import DEFAULT_TIMEZONE
from app.attendance.schemas import PolicyPreview, PolicyRules, VersionRules
from app.attendance.services.policy_versions import (
    effective_layers, lock_organization, merge_rules, record_legacy,
)
from app.models.entities import AttendanceEmergencyPolicy, AttendancePolicy, AttendancePolicyVersion, Office, Organization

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


async def employee_policy(db, *, employee, office_id, on_date, now):
    """Adapt published layers for callers using the original policy response schema."""
    org = employee.organization_id
    if office_id:
        scope = PolicyPreview(office_id=office_id, position_id=employee.position_id, on_date=on_date)
        layers = await effective_layers(db, org, scope)
    else:
        layers = list(await db.scalars(select(AttendancePolicyVersion).where(
            AttendancePolicyVersion.organization_id == org, AttendancePolicyVersion.office_id.is_(None),
            AttendancePolicyVersion.status == "active", AttendancePolicyVersion.approval_status == "approved",
            AttendancePolicyVersion.legacy.is_(False), AttendancePolicyVersion.effective_from <= on_date,
            AttendancePolicyVersion.effective_until.is_(None) | (AttendancePolicyVersion.effective_until >= on_date)
        )))
    if not any(not layer.legacy for layer in layers):
        return await resolve_policy(db, organization_id=org, office_id=office_id, on_date=on_date, now=now)
    site = await db.scalar(select(Office).where(Office.id == office_id, Office.organization_id == org))
    values = PolicyRules.model_validate(merge_rules(layers, site)["rules"]).model_dump()
    selected = layers[-1]
    return AttendancePolicy(id=selected.id, organization_id=org, office_id=selected.office_id,
                            code=selected.code, name=selected.name, status="active",
                            effective_from=max(v.effective_from for v in layers),
                            effective_until=min(v.effective_until or date.max for v in layers),
                            created_at=selected.created_at, **values)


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
    await lock_organization(db, organization_id)
    today = date.today()
    if await db.scalar(select(AttendancePolicyVersion.id).where(
        AttendancePolicyVersion.organization_id == organization_id,
        AttendancePolicyVersion.office_id.is_(None), AttendancePolicyVersion.status == "active",
        AttendancePolicyVersion.approval_status == "approved", AttendancePolicyVersion.legacy.is_(False),
        AttendancePolicyVersion.effective_from <= today,
        AttendancePolicyVersion.effective_until.is_(None) | (AttendancePolicyVersion.effective_until >= today)
    ).limit(1)):
        return None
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
        ).union_all(select(AttendancePolicyVersion.id).where(
            AttendancePolicyVersion.organization_id == organization_id,
            AttendancePolicyVersion.code == code,
        )).limit(1)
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
        timezone=organization.timezone or DEFAULT_TIMEZONE,
        effective_from=today,
        effective_until=today + timedelta(days=365),
        status="active",
    )
    db.add(policy)
    await db.flush()
    await record_legacy(db, policy, "Legacy bootstrap")
    return policy


def snapshot_policy(policy: AttendancePolicy, office: Office | None) -> PolicySnapshot:
    """Create the immutable policy snapshot stored with an attendance decision."""
    return PolicySnapshot(
        policy_id=policy.id,
        organization_id=policy.organization_id,
        office_id=policy.office_id,
        values=policy_values(policy, office),
    )


async def decision_policy(db, employee, office, workday, now, *, record=None, duty=None):
    """Resolve from trusted employee and duty data, or reuse the original check-in."""
    org_id = employee.organization_id
    if not office or office.organization_id != org_id or office.deleted_at or office.status != "active":
        raise ValidationError("Invalid attendance office")
    if record and (record.organization_id, record.employee_id, record.office_id) != (
        org_id, employee.id, office.id
    ):
        raise ValidationError("Invalid attendance record scope")
    async def finalize(snapshot):
        snapshot = await driver_policy(db, snapshot, employee, record, duty, _setting_bool("biometric_enabled"), office.id, workday)
        # Re-evaluate the temporary window for each event without changing the original rules.
        snapshot.values.pop("emergency_window", None)
        if snapshot.values.get("policy_versions"):
            rule = await db.scalar(select(AttendanceEmergencyPolicy).where(
                AttendanceEmergencyPolicy.organization_id == org_id,
                AttendanceEmergencyPolicy.office_id == office.id,
                AttendanceEmergencyPolicy.status == "approved",
                AttendanceEmergencyPolicy.decided_at <= now,
                AttendanceEmergencyPolicy.starts_at <= now,
                AttendanceEmergencyPolicy.ends_at > now,
            ))
            if rule:
                snapshot.values["emergency_window"] = {
                    "id": str(rule.id), "extra_minutes": rule.extra_minutes,
                    "starts_at": rule.starts_at.isoformat(), "ends_at": rule.ends_at.isoformat(),
                }
        return snapshot

    saved = record.policy_snapshot if record else None
    if saved and (saved.get("policy_versions") or saved.get("driver_location")):
        return await finalize(PolicySnapshot(UUID(saved["policy_id"]), org_id, office.id, dict(saved)))

    scope = PolicyPreview(office_id=office.id, position_id=employee.position_id, on_date=workday)
    layers = await effective_layers(db, org_id, scope)
    if not any(not layer.legacy for layer in layers):
        legacy = await resolve_policy(
            db, organization_id=org_id, office_id=office.id, on_date=workday, now=now
        )
        return await finalize(snapshot_policy(legacy, office))

    merged = merge_rules(layers, office)
    rules = VersionRules.model_validate(merged["rules"]).model_dump()
    if rules["biometric_required"] and not _setting_bool("biometric_enabled"):
        raise ValidationError("Verifikasi wajah wajib tetapi layanan belum aktif.", code="biometric_unavailable")
    rules["offline_window_minutes"] = min(
        rules["offline_window_minutes"], _setting_int("attendance_offline_window_minutes", 1440)
    )
    selected = layers[-1]
    rules.update(
        policy_id=str(selected.id), organization_id=str(org_id), office_id=str(office.id),
        code=selected.code, name=selected.name, timezone=office.timezone,
        position_id=str(employee.position_id) if employee.position_id else None,
        policy_versions=[str(layer.id) for layer in layers], rule_sources=merged["sources"],
        workday=workday.isoformat(), assignment_id=str(duty.id) if duty else None,
        max_clock_skew_seconds=_setting_int("attendance_max_clock_skew_seconds", 300),
    )
    return await finalize(PolicySnapshot(selected.id, org_id, office.id, rules))


def policy_references(rules):
    """Reference the original policy and the event-specific extension without exposing evidence."""
    return {
        "policy_id": rules.get("policy_id"),
        "policy_versions": rules.get("policy_versions", []),
        "emergency_policy_id": (rules.get("emergency_window") or {}).get("id"),
    }
