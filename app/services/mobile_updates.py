"""Android compatibility decisions for an authenticated installation."""

import hashlib
import re

from fastapi import HTTPException
from sqlalchemy import select

from app.core.config import get_settings
from app.models.entities import InstallationKey, MobileRevision, PersonalBinding
from app.services.android_attestation import expected_package

BUILD_FIELDS = {"minimum_build", "recommended_build", "latest_build", "critical_build"}
FIELDS = BUILD_FIELDS | {"rollout_percent"}


def validate_policy(values, before):
    for key in BUILD_FIELDS.intersection(values):
        value = values[key]
        if (
            not isinstance(value, str)
            or not re.fullmatch(r"[1-9][0-9]{0,9}", value)
            or int(value) > 2100000000
        ):
            raise HTTPException(422, "invalid_android_build")
    if int(values.get("critical_build", 0)) < int(before.get("critical_build", 0)):
        raise HTTPException(422, "critical_floor_cannot_decrease")
    active = FIELDS.intersection(values)
    if not active:
        return
    latest = int(values.get("latest_build", 0))
    minimum = int(values.get("minimum_build", 0))
    recommended = int(values.get("recommended_build", latest))
    critical = int(values.get("critical_build", 0))
    if (
        not latest
        or not minimum <= recommended <= latest
        or critical > latest
        or values.get("rollout_percent") not in {"0", "5", "20", "50", "100"}
    ):
        raise HTTPException(422, "invalid_rollout")
    settings = get_settings()
    if (minimum or critical) and settings.apk_security_mode != "enforce":
        raise HTTPException(422, "verified_apk_required")
    if minimum and minimum > settings.mobile_recovery_verified_build:
        raise HTTPException(422, "queue_recovery_required")


def evaluate(settings, bucket, build, verified, environment):
    latest = int(settings.get("latest_build", 0))
    minimum = int(settings.get("minimum_build", 0))
    critical = int(settings.get("critical_build", 0))
    recommended = int(settings.get("recommended_build", 0))
    enrolled = bucket < int(settings.get("rollout_percent", 0))
    required = (verified or 0) < max(critical, minimum if enrolled else 0)
    installed = verified if verified is not None else build
    status = "current"
    if required:
        status = "required"
    elif enrolled and (installed is None or installed < latest):
        status = "recommended" if recommended and (installed or 0) < recommended else "optional"
    return {
        "status": status,
        "minimum_build": max(critical, minimum if enrolled else 0),
        "latest_build": latest if enrolled or required else None,
        "recommended_build": recommended if enrolled else None,
        "restricted_operations": ["check_in_session"] if required else [],
        "destination": "https://play.google.com/store/apps/details?id="
        + expected_package(environment),
    }


async def decision(db, user, binding_id):
    settings = (
        await db.scalar(
            select(MobileRevision.settings)
            .where(MobileRevision.scope == "platform")
            .order_by(MobileRevision.version.desc())
            .limit(1)
        )
        or {}
    )
    build = verified = None
    if binding_id and "latest_build" in settings:
        row = (
            await db.execute(
                select(InstallationKey.app_version, InstallationKey.verified_build)
                .join(PersonalBinding, PersonalBinding.key_id == InstallationKey.id)
                .where(
                    PersonalBinding.id == binding_id,
                    PersonalBinding.user_id == user.id,
                    PersonalBinding.organization_id == user.organization_id,
                    InstallationKey.organization_id == user.organization_id,
                    PersonalBinding.state == "active",
                )
            )
        ).first()
        if row:
            verified = row.verified_build
            match = re.search(r"\+([0-9]{1,10})$", row.app_version or "")
            if match:
                build = int(match[1])
    bucket = int.from_bytes(hashlib.sha256(user.id.bytes).digest()[:8], "big") % 100
    return evaluate(settings, bucket, build, verified, get_settings().app_env)
