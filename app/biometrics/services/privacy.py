"""Consent applies to one employee account and purpose, including delayed uploads."""

import itertools
from datetime import timedelta
from math import ceil

from sqlalchemy import select, update

from app.core.exceptions import AppError, ConflictError
from app.models.entities import (
    BiometricProfile,
    BiometricTemplate,
    BiometricVerificationAttempt,
    BiometricVerificationSession,
    Employee,
    FaceEnrollmentSession,
    PrivacyCase,
    utcnow,
)
from app.services.privacy_holds import lock_holds


class FaceCooldown(AppError):
    status_code = 429
    code = "face_cooldown"


async def require_consent(db, org, employee):
    await lock_holds(db)
    expires = await db.scalar(
        select(PrivacyCase.review_at)
        .join(Employee, Employee.id == PrivacyCase.employee_id)
        .where(
            Employee.organization_id == org,
            Employee.id == employee,
            PrivacyCase.organization_id == org,
            PrivacyCase.subject_user == Employee.user_id,
            PrivacyCase.kind == "face_consent",
            PrivacyCase.state == "active",
            PrivacyCase.review_at > utcnow(),
        )
    )
    if not expires:
        raise ConflictError(
            "Persetujuan wajah belum aktif. Hubungi supervisor untuk absensi alternatif atau HR untuk bantuan.",
            code="face_consent_required",
        )
    return expires


async def withdraw(db, org, employee):
    # The register holds the exclusive privacy lock. Preserve bytes under hold.
    now = utcnow()
    for model, states in (
        (FaceEnrollmentSession, ("awaiting_capture", "captured", "submitted", "pending_approval")),
        (BiometricVerificationSession, ("awaiting_capture",)),
    ):
        await db.execute(
            update(model)
            .where(
                model.organization_id == org,
                model.employee_id == employee,
                model.status.in_(states),
            )
            .values(status="expired")
        )
    await db.execute(
        update(BiometricTemplate)
        .where(
            BiometricTemplate.organization_id == org,
            BiometricTemplate.employee_id == employee,
        )
        .values(template_status="revoked", revoked_at=now, expires_at=now)
    )
    await db.execute(
        update(BiometricProfile)
        .where(
            BiometricProfile.organization_id == org,
            BiometricProfile.employee_id == employee,
        )
        .values(active_template_id=None, enrollment_status="revoked", status="revoked")
    )


async def allow_attempt(db, org, employee):
    await db.scalar(
        select(Employee.id)
        .where(
            Employee.id == employee,
            Employee.organization_id == org,
        )
        .with_for_update()
    )
    await require_consent(db, org, employee)
    attempt = BiometricVerificationAttempt
    rows = (
        await db.execute(
            select(attempt.verification_status, attempt.created_at)
            .where(
                attempt.organization_id == org,
                attempt.employee_id == employee,
            )
            .order_by(attempt.created_at.desc(), attempt.id.desc())
            .limit(3)
        )
    ).all()
    pause = timedelta(seconds=60)
    now = utcnow()
    if (
        len(rows) == 3
        and all(row.verification_status == "rejected" for row in rows)
        and rows[0].created_at + pause > now
        and all(a.created_at - b.created_at < pause for a, b in itertools.pairwise(rows))
    ):
        error = FaceCooldown(
            "Jeda 60 detik sejak kegagalan ketiga. Hubungi supervisor untuk absensi alternatif "
            "atau minta HR memperbarui data wajah."
        )
        error.headers = {
            "Retry-After": str(ceil((rows[0].created_at + pause - now).total_seconds()))
        }
        raise error
