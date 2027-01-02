from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select

from app.core.exceptions import ForbiddenError, ValidationError
from app.models.entities import DriverLicense
from app.permissions.context import HR_ADMIN
from app.repositories.tenant import require_active_organization


class LocationRule(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    mode: Literal["free", "pool", "combined", "custom"] = "free"
    radius_meters: int | None = Field(None, gt=0)
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)

    @model_validator(mode="after")
    def check_point(self):
        coordinates = (self.latitude, self.longitude)
        if self.mode == "custom":
            if None in coordinates:
                raise ValueError("Titik khusus memerlukan kedua koordinat")
        elif coordinates != (None, None):
            raise ValueError("Koordinat hanya untuk titik khusus")
        return self


def require_driver_admin(ctx, org_id):
    if not ctx.is_super_admin and not any(
        grant.name == HR_ADMIN and grant.organization_id == org_id and grant.office_id is None
        for grant in ctx.all_grants
    ):
        raise ForbiddenError("Akses HR organisasi diperlukan")


async def require_enabled(db, org_id):
    org = await require_active_organization(db, org_id)
    if not org.driver_enabled:
        raise ForbiddenError("Layanan Driver belum aktif")
    return org


def entry_service(employee, duty):
    line = getattr(duty, "service_line", None)
    if line in {"security", "cleaning", "manpower", "driver"}:
        return line
    return getattr(employee, "service_line", None)


def apply_location(rules, rule, *, checkout):
    rules["driver_location"] = rule.model_dump()
    rules["biometric_required"] = True
    rules["geofence_required"] = rule.mode in {"pool", "custom"} or (
        rule.mode == "combined" and not checkout
    )
    rules["outside_geofence_action"] = "reject"
    if rule.radius_meters is not None:
        rules["geofence_radius_meters"] = rule.radius_meters
    rules.setdefault("max_gps_age_seconds", 30)
    rules.setdefault("detect_mock_location", True)


def scoped_settings(settings, office_id, position_id, attendance=None):
    """Overlay individual rules in specificity order, independent of input order."""
    values = dict(settings or {})
    overrides = values.pop("overrides", [])
    sources = (attendance or {}).get("rule_sources", {})
    for scope, position in (("office", None), ("position", str(position_id) if position_id else None)):
        if scope == "position" and position is None:
            continue
        # A more specific published attendance threshold beats a broader fleet default.
        origin = sources.get("overtime_minimum_minutes", {}).get("scope")
        if origin == scope or (scope == "office" and not sources and (attendance or {}).get("office_id")):
            values["overtime_minutes"] = attendance["overtime_minimum_minutes"]
        radius_scope = sources.get("geofence_radius_meters", {}).get("scope")
        if radius_scope == scope or (scope == "office" and radius_scope == "legacy_office"):
            values["location"] = dict(values.get("location") or {}, radius_meters=attendance["geofence_radius_meters"])
        for layer in overrides:
            if layer["office_id"] == str(office_id) and layer.get("position_id") == position:
                values.update({k: v for k, v in layer.items()
                               if k not in {"office_id", "position_id", "location"} and v is not None})
                if location := layer.get("location"):
                    radius = (values.get("location") or {}).get("radius_meters")
                    values["location"] = dict(location, radius_meters=location.get("radius_meters") or radius)
    return values


async def driver_policy(db, snapshot, employee, record, duty, biometric_enabled, office_id=None, workday=None):
    saved = record.policy_snapshot if record else None
    line = getattr(record, "service_line_at_entry", None) or entry_service(employee, duty)
    if line != "driver":
        return snapshot
    org = await require_enabled(db, employee.organization_id)
    if not biometric_enabled:
        raise ValidationError("Verifikasi wajah Driver belum tersedia", code="biometric_unavailable")
    config = (saved or {}).get("driver_location") or getattr(duty, "driver_location", None)
    defaults = scoped_settings(org.driver_settings, office_id or snapshot.office_id, employee.position_id, snapshot.values)
    if not saved:
        from app.driver.placements import at_site
        placement, contract = await at_site(db, org.id, employee.id, office_id, workday)
        if placement:
            if org.driver_outsourcing:
                from app.driver.outsourcing import effective
                terms = effective(contract, workday)
                if not terms or placement.reserve:
                    raise ValidationError("Periksa kebijakan kontrak dan penempatan aktif.")
                base = dict(org.driver_settings or {})
                base.update(normal_minutes=terms["normal_minutes"], break_mode=terms["break_mode"],
                            automatic_break_minutes=terms["break_minutes"])
                defaults = scoped_settings(base, office_id or snapshot.office_id, employee.position_id, snapshot.values)
                snapshot.values.update(driver_consecutive_days=terms.get("consecutive_days"),
                    driver_max_minutes=terms["max_minutes"], driver_outsourcing=True, driver_activity=terms["activity"],
                    driver_terms={k: terms[k] for k in ("version", "classes", "activity", "replacement")})
            defaults.update(placement.terms)
            defaults["unscheduled"] = defaults["work_mode"] in ("order", "flexible")
            config = config or placement.terms.get("location")
            snapshot.values.update(driver_placement=str(placement.id), driver_client=str(placement.client_id),
                                   driver_contract=str(contract.id))
        snapshot.values.update(
            driver_category=await db.scalar(select(DriverLicense.category).where(
                DriverLicense.organization_id == org.id, DriverLicense.employee_id == employee.id)),
            driver_break_mode=defaults.get("break_mode", "manual"),
            driver_work_mode=defaults.get("work_mode", "fixed"),
            driver_normal_minutes=defaults.get("normal_minutes", 480),
            driver_unscheduled=bool(defaults.get("unscheduled")),
            driver_break_minutes=defaults.get("automatic_break_minutes", 0),
            allowed_late_checkout_minutes=snapshot.values.get("allowed_late_checkout_minutes", 120),
        )
        snapshot.values["allow_offline_submission"] = bool(
            snapshot.values.get("allow_offline_submission") and defaults.get("offline", False)
        )
        if "overtime_minutes" in defaults:
            snapshot.values["overtime_minimum_minutes"] = defaults["overtime_minutes"]
        if "version" in defaults:
            snapshot.values["driver_settings_version"] = defaults["version"]
    rule = LocationRule.model_validate(config or defaults.get("location") or {})
    apply_location(snapshot.values, rule, checkout=record is not None)
    return snapshot
