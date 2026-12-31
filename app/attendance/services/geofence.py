"""Server-side geofence validation using PostGIS geography arithmetic."""

from datetime import datetime, timezone
from math import isfinite
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import GeofenceResult
from app.core.config import get_settings
from app.core.exceptions import ValidationError

_DEFAULT_MAX_GPS_ACCURACY_METERS = 50.0
_DEFAULT_MAX_CLOCK_SKEW_SECONDS = 300


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.tzinfo.utcoffset(value) is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _number(policy: dict[str, Any], name: str, default: float) -> float:
    raw = policy.get(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return default
    return value if isfinite(value) and value >= 0 else default


async def validate_geofence(
    db: AsyncSession,
    *,
    organization_id: UUID,
    office_id: UUID,
    latitude: float,
    longitude: float,
    gps_accuracy_meters: float,
    policy: dict[str, Any],
    device_timestamp: datetime,
    server_timestamp: datetime,
    allow_device_time_skew: bool = False,
) -> GeofenceResult:
    """Validate submitted coordinates against the office's PostGIS geography.

    All distance decisions are computed by PostgreSQL/PostGIS; no client-supplied
    distance or Python haversine approximation is ever trusted.
    """
    try:
        lat, lon, accuracy = float(latitude), float(longitude), float(gps_accuracy_meters)
    except (TypeError, ValueError) as exc:
        raise ValidationError("Location values must be finite numbers") from exc

    if not isfinite(lat) or not -90.0 <= lat <= 90.0:
        raise ValidationError("Latitude must be a finite value between -90 and 90")
    if not isfinite(lon) or not -180.0 <= lon <= 180.0:
        raise ValidationError("Longitude must be a finite value between -180 and 180")
    if not isfinite(accuracy) or accuracy < 0:
        raise ValidationError("GPS accuracy must be a finite non-negative number")

    office_row = (
        await db.execute(
            text(
                "SELECT organization_id, status, deleted_at, geofence_radius, "
                "geofence_override_enabled FROM offices "
                "WHERE id = CAST(:office_id AS uuid)"
            ),
            {"office_id": str(office_id)},
        )
    ).mappings().first()

    if (
        office_row is None
        or str(office_row["organization_id"]) != str(organization_id)
        or office_row["status"] != "active"
        or office_row["deleted_at"] is not None
    ):
        raise ValidationError(
            "Office is not authorized for this employee", code="unauthorized_office"
        )

    if office_row["geofence_override_enabled"] and not policy.get("policy_versions") and not policy.get("driver_location"):
        allowed_radius = int(office_row["geofence_radius"])
    else:
        configured = policy.get("geofence_radius_meters")
        if configured is None:
            try:
                configured = get_settings().default_geofence_radius_meters
            except Exception:
                configured = 100
        try:
            allowed_radius = int(configured)
        except (TypeError, ValueError) as exc:
            raise ValidationError("Geofence radius is not configured") from exc
    allowed_radius = max(0, allowed_radius)

    point = policy.get("driver_location") or {}
    custom = point.get("mode") == "custom"
    origin = "ST_SetSRID(ST_MakePoint(:origin_lon, :origin_lat), 4326)::geography" if custom else "location"
    geo_row = (
        await db.execute(
            text(
                "SELECT ST_DWithin("
                f"  {origin}, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius"
                ") AS within_radius, "
                "ST_Distance("
                f"  {origin}, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography"
                ") AS distance_meters "
                "FROM offices WHERE id = CAST(:office_id AS uuid)"
            ),
            {
                "office_id": str(office_id),
                "origin_lon": point.get("longitude"), "origin_lat": point.get("latitude"),
                "lon": lon,
                "lat": lat,
                "radius": allowed_radius,
            },
        )
    ).mappings().first()

    distance = float(geo_row["distance_meters"]) if geo_row and geo_row["distance_meters"] is not None else None
    max_accuracy = _number(
        policy, "max_gps_accuracy_meters", _DEFAULT_MAX_GPS_ACCURACY_METERS
    )
    if accuracy > max_accuracy:
        return GeofenceResult(
            status="poor_accuracy",
            distance_meters=distance,
            allowed_radius_meters=allowed_radius,
            gps_accuracy_meters=accuracy,
            office_id=office_id,
            reason="gps_accuracy_exceeded",
        )

    max_skew = _number(
        policy, "max_clock_skew_seconds", float(_DEFAULT_MAX_CLOCK_SKEW_SECONDS)
    )
    skew_seconds = abs(
        (_as_utc(device_timestamp) - _as_utc(server_timestamp)).total_seconds()
    )
    # Offline batches are validated for staleness/future timestamps before the
    # engine is called. Their device clock is evidence only, so it must not turn
    # a valid in-window offline event into a geofence review item.
    if not allow_device_time_skew and skew_seconds > max_skew:
        return GeofenceResult(
            status="manual_review",
            distance_meters=distance,
            allowed_radius_meters=allowed_radius,
            gps_accuracy_meters=accuracy,
            office_id=office_id,
            reason="device_clock_inconsistency",
        )

    if distance is None or geo_row is None or geo_row["within_radius"] is None:
        return GeofenceResult(
            status="unavailable",
            distance_meters=None,
            allowed_radius_meters=allowed_radius,
            gps_accuracy_meters=accuracy,
            office_id=office_id,
            reason="geofence_unavailable",
        )

    status = "inside" if bool(geo_row["within_radius"]) else "outside"
    return GeofenceResult(
        status=status,
        distance_meters=distance,
        allowed_radius_meters=allowed_radius,
        gps_accuracy_meters=accuracy,
        office_id=office_id,
        reason=None if status == "inside" else "outside_geofence",
    )
