from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.models.entities import (
    BiometricAuditLog,
    BiometricProfile,
    BiometricTemplate,
    BiometricVerificationAttempt,
    BiometricVerificationSession,
    FaceEnrollmentAttempt,
    FaceEnrollmentSession,
)
from app.services.audit_service import redact


async def get_profile(
    db: AsyncSession, organization_id: UUID, employee_id: UUID
) -> BiometricProfile | None:
    return await db.scalar(
        select(BiometricProfile).where(
            BiometricProfile.organization_id == organization_id,
            BiometricProfile.employee_id == employee_id,
        )
    )


async def require_profile(
    db: AsyncSession, organization_id: UUID, employee_id: UUID
) -> BiometricProfile:
    profile = await get_profile(db, organization_id, employee_id)
    if profile is None:
        raise NotFoundError("Biometric profile not found")
    return profile


async def get_template(
    db: AsyncSession, organization_id: UUID, template_id: UUID
) -> BiometricTemplate | None:
    return await db.scalar(
        select(BiometricTemplate).where(
            BiometricTemplate.id == template_id,
            BiometricTemplate.organization_id == organization_id,
        )
    )


def usable_template():
    now = func.statement_timestamp()
    return (BiometricTemplate.created_at > now - timedelta(days=get_settings().biometric_template_retention_days)) & (
        or_(BiometricTemplate.expires_at.is_(None), BiometricTemplate.expires_at > now)
    ) & BiometricTemplate.revoked_at.is_(None)


async def active_template(
    db: AsyncSession, organization_id: UUID, employee_id: UUID, *, include_expired: bool = False
) -> BiometricTemplate | None:
    return await db.scalar(
        select(BiometricTemplate).where(
            True if include_expired else usable_template(),
            BiometricTemplate.organization_id == organization_id,
            BiometricTemplate.employee_id == employee_id,
            BiometricTemplate.template_status == "active",
        )
    )


async def get_enrollment_session(
    db: AsyncSession, organization_id: UUID, session_id: UUID
) -> FaceEnrollmentSession | None:
    return await db.scalar(
        select(FaceEnrollmentSession).where(
            FaceEnrollmentSession.id == session_id,
            FaceEnrollmentSession.organization_id == organization_id,
        )
    )


async def get_verification_session(
    db: AsyncSession, organization_id: UUID, session_id: UUID
) -> BiometricVerificationSession | None:
    return await db.scalar(
        select(BiometricVerificationSession).where(
            BiometricVerificationSession.id == session_id,
            BiometricVerificationSession.organization_id == organization_id,
        )
    )


async def enrollment_attempts(
    db: AsyncSession, organization_id: UUID, session_id: UUID
) -> list[FaceEnrollmentAttempt]:
    result = await db.scalars(
        select(FaceEnrollmentAttempt)
        .where(
            FaceEnrollmentAttempt.organization_id == organization_id,
            FaceEnrollmentAttempt.session_id == session_id,
        )
        .order_by(FaceEnrollmentAttempt.created_at.asc())
    )
    return list(result.all())


async def log_biometric_audit(
    db: AsyncSession,
    *,
    organization_id: UUID,
    action: str,
    result: str,
    employee_id: UUID | None = None,
    actor_user_id: UUID | None = None,
    resource_id: UUID | None = None,
    metadata: dict | None = None,
) -> BiometricAuditLog:
    entry = BiometricAuditLog(
        organization_id=organization_id,
        employee_id=employee_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_id=resource_id,
        result=result,
        metadata_json=redact(metadata) if metadata else {},
    )
    db.add(entry)
    return entry
