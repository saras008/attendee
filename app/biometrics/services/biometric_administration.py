import uuid
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import and_, case, func, literal, select
from sqlalchemy import update as sql_update
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.repositories import biometrics
from app.biometrics.services import biometric_enrollment
from app.biometrics.services._common import require_manageable_employee, utcnow
from app.biometrics.services.pipeline import FaceProcessingPipeline
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    BiometricAuditLog,
    BiometricModelCatalog,
    BiometricProfile,
    BiometricTemplate,
    BiometricVerificationAttempt,
    Employee,
    EmployeeOffice,
    FaceEnrollmentSession,
    Organization,
)
from app.permissions.context import (
    AUDITOR,
    BIOMETRIC_AUDIT_ROLES,
    BIOMETRIC_READ_ROLES,
    BUJP_ADMIN,
    HR_ADMIN,
    KORLAP,
    OFFICE_ADMIN,
    SQUAD_LEADER,
    SUPER_ADMIN,
    SUPERVISOR,
    TenantContext,
)
from app.services.privacy_holds import held, lock_holds

BIOMETRIC_OFFICE_ROLES = {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}


async def get_status(
    db: AsyncSession, ctx: TenantContext, employee_id: uuid.UUID
) -> dict:
    employee = await require_manageable_employee(db, ctx, employee_id)
    profile = await biometrics.get_profile(db, employee.organization_id, employee_id)
    template = await biometrics.active_template(db, employee.organization_id, employee_id)
    return {
        "employee_id": employee_id,
        "profile_status": profile.status if profile else "not_enrolled",
        "enrollment_status": profile.enrollment_status if profile else "not_enrolled",
        "active_template_id": template.id if template else None,
        "model_name": template.model_name if template else None,
        "model_version": template.model_version if template else None,
        "quality_score": template.quality_score if template else None,
        "expires_at": template.expires_at if template else None,
        "revoked_at": template.revoked_at if template else None,
    }


async def list_enrollments(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    status_filter: str | None = None,
    organization_id: uuid.UUID | None = None,
) -> tuple[list[FaceEnrollmentSession], int]:
    from app.repositories.base import paginate

    stmt = select(FaceEnrollmentSession)
    if not ctx.is_super_admin:
        stmt = stmt.where(FaceEnrollmentSession.organization_id.in_(ctx.organization_ids))
    if organization_id is not None:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Biometric enrollment is outside your organization scope")
        stmt = stmt.where(FaceEnrollmentSession.organization_id == organization_id)
    if status_filter:
        stmt = stmt.where(FaceEnrollmentSession.status == status_filter)
    stmt = stmt.order_by(FaceEnrollmentSession.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def get_enrollment(
    db: AsyncSession, ctx: TenantContext, enrollment_id: uuid.UUID
) -> tuple[FaceEnrollmentSession, list]:
    session = await db.get(FaceEnrollmentSession, enrollment_id)
    if session is None:
        raise NotFoundError("Enrollment not found")
    ctx.assert_org_access(session.organization_id)
    await require_manageable_employee(db, ctx, session.employee_id)
    attempts = await biometrics.enrollment_attempts(db, session.organization_id, session.id)
    return session, attempts


async def _review_enrollment(
    db: AsyncSession,
    ctx: TenantContext,
    enrollment_id: uuid.UUID,
    *,
    approved: bool,
) -> FaceEnrollmentSession:
    session = await db.get(FaceEnrollmentSession, enrollment_id)
    if session is None:
        raise NotFoundError("Enrollment not found")
    ctx.assert_org_access(session.organization_id)
    await require_manageable_employee(db, ctx, session.employee_id)
    if session.status != "pending_approval" or session.submitted_template_id is None:
        raise ConflictError("Enrollment is not awaiting approval")
    organization_id = session.organization_id
    template = await biometrics.get_template(
        db, organization_id, session.submitted_template_id
    )
    if template is None or template.template_status != "pending":
        raise ConflictError("Enrollment template is unavailable")
    profile = await biometrics.require_profile(db, organization_id, session.employee_id)

    if approved:
        from app.biometrics.services.privacy import require_consent
        await require_consent(db, organization_id, session.employee_id)
        if not await db.scalar(select(BiometricTemplate.id).where(
            BiometricTemplate.id == template.id, BiometricTemplate.organization_id == organization_id,
            BiometricTemplate.employee_id == session.employee_id, biometrics.usable_template(),
        )):
            raise ConflictError("Enrollment template is no longer eligible")
        await db.execute(
            sql_update(BiometricTemplate)
            .where(
                BiometricTemplate.organization_id == organization_id,
                BiometricTemplate.employee_id == session.employee_id,
                BiometricTemplate.template_status == "active",
            )
            .values(template_status="revoked", revoked_at=utcnow())
        )
        template.template_status = "active"
        profile.status = "active"
        profile.enrollment_status = "enrolled"
        profile.active_template_id = template.id
        session.status = "approved"
        action = "enrollment.approved"
        result = "success"
    else:
        template.template_status = "revoked"
        template.revoked_at = utcnow()
        profile.status = "revoked"
        profile.enrollment_status = "rejected"
        profile.active_template_id = None
        session.status = "rejected"
        action = "enrollment.rejected"
        result = "failure"

    session.completed_at = utcnow()
    await biometrics.log_biometric_audit(
        db,
        organization_id=organization_id,
        employee_id=session.employee_id,
        actor_user_id=ctx.user.id,
        action=action,
        resource_id=session.id,
        result=result,
        metadata={"template_id": str(template.id)},
    )
    await db.flush()
    return session


async def approve(db: AsyncSession, ctx: TenantContext, enrollment_id: uuid.UUID):
    return await _review_enrollment(db, ctx, enrollment_id, approved=True)


async def reject(db: AsyncSession, ctx: TenantContext, enrollment_id: uuid.UUID):
    return await _review_enrollment(db, ctx, enrollment_id, approved=False)


async def revoke_template(
    db: AsyncSession, ctx: TenantContext, employee_id: uuid.UUID
) -> dict:
    employee = await require_manageable_employee(db, ctx, employee_id)
    template = await biometrics.active_template(db, employee.organization_id, employee_id, include_expired=True)
    if template is None:
        raise NotFoundError("No active biometric template")
    template.template_status = "revoked"
    template.revoked_at = utcnow()
    profile = await biometrics.get_profile(db, employee.organization_id, employee_id)
    if profile:
        profile.status = "revoked"
        profile.enrollment_status = "revoked"
        profile.active_template_id = None
    await biometrics.log_biometric_audit(
        db,
        organization_id=employee.organization_id,
        employee_id=employee_id,
        actor_user_id=ctx.user.id,
        action="template.revoked",
        resource_id=template.id,
        result="success",
    )
    await db.flush()
    return {"template_id": template.id, "status": "revoked"}


async def delete_template(
    db: AsyncSession, ctx: TenantContext, employee_id: uuid.UUID
) -> dict:
    employee = await require_manageable_employee(db, ctx, employee_id)
    await lock_holds(db)
    if await db.scalar(select(held(employee.organization_id, employee_id))):
        raise ConflictError("Template deletion is under privacy review")
    active = await biometrics.active_template(db, employee.organization_id, employee_id, include_expired=True)
    if active is not None:
        raise ConflictError("Revoke the active template before deleting it")
    templates = (
        await db.scalars(
            select(BiometricTemplate).where(
                BiometricTemplate.organization_id == employee.organization_id,
                BiometricTemplate.employee_id == employee_id,
                BiometricTemplate.template_status != "active",
            )
        )
    ).all()
    if not templates:
        raise NotFoundError("No biometric template to delete")
    for template in templates:
        await db.delete(template)
    profile = await biometrics.get_profile(db, employee.organization_id, employee_id)
    if profile:
        profile.active_template_id = None
        profile.status = "revoked"
        profile.enrollment_status = "revoked"
    await biometrics.log_biometric_audit(
        db,
        organization_id=employee.organization_id,
        employee_id=employee_id,
        actor_user_id=ctx.user.id,
        action="template.deleted",
        resource_id=templates[0].id,
        result="success",
        metadata={"deleted_count": len(templates)},
    )
    await db.flush()
    return {"deleted_count": len(templates)}


async def reenroll(
    db: AsyncSession,
    ctx: TenantContext,
    employee_id: uuid.UUID,
    pipeline: FaceProcessingPipeline,
) -> tuple[FaceEnrollmentSession, str, str]:
    employee = await require_manageable_employee(db, ctx, employee_id)
    active = await biometrics.active_template(db, employee.organization_id, employee_id, include_expired=True)
    if active:
        await revoke_template(db, ctx, employee_id)
    return await biometric_enrollment.create_session(db, ctx, employee_id, pipeline)


async def model_info(db: AsyncSession) -> dict:
    settings = get_settings()
    rows = (await db.scalars(select(BiometricModelCatalog).order_by(BiometricModelCatalog.name))).all()
    return {
        "detector": settings.biometric_detection_model_name,
        "detector_version": settings.biometric_detection_model_version,
        "recognizer": settings.biometric_recognition_model_name,
        "recognizer_version": settings.biometric_recognition_model_version,
        "embedding_dimension": settings.biometric_embedding_dimension,
        "liveness_method": settings.biometric_liveness_method,
        "similarity_threshold": settings.biometric_similarity_threshold,
        "threshold_calibrated": settings.biometric_threshold_calibrated,
        "catalog": rows,
    }


async def model_health(db: AsyncSession) -> dict:
    settings = get_settings()
    detector_available = Path(settings.biometric_detector_model_path).exists()
    if not detector_available and not settings.biometric_require_onnx_models:
        import cv2

        detector_available = (
            Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
        ).exists()
    recognizer_available = Path(settings.biometric_recognizer_model_path).exists()
    encryption = get_settings().biometric_encryption_keys
    active_count = int(
        await db.scalar(
            select(func.count())
            .select_from(BiometricTemplate)
            .where(BiometricTemplate.template_status == "active")
        ) or 0
    )
    if not settings.biometric_enabled:
        return {
            "status": "disabled",
            "enabled": False,
            "ready": False,
            "detector_available": detector_available,
            "recognizer_available": recognizer_available,
            "encryption_key_version": settings.biometric_active_key_version,
            "encryption_key_versions": sorted(encryption),
            "threshold_calibrated": settings.biometric_threshold_calibrated,
            "active_templates": active_count,
        }
    healthy = (
        detector_available
        and recognizer_available
        and bool(encryption)
        and settings.biometric_threshold_calibrated
    )
    return {
        "status": "healthy" if healthy else "degraded",
        "enabled": True,
        "ready": healthy,
        "detector_available": detector_available,
        "recognizer_available": recognizer_available,
        "encryption_key_version": settings.biometric_active_key_version,
        "encryption_key_versions": sorted(encryption),
        "threshold_calibrated": settings.biometric_threshold_calibrated,
        "active_templates": active_count,
    }


async def list_biometric_audit_logs(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: uuid.UUID | None = None,
) -> tuple[list[BiometricAuditLog], int]:
    from app.repositories.base import paginate

    stmt = select(BiometricAuditLog)
    if not ctx.is_super_admin:
        stmt = stmt.where(BiometricAuditLog.organization_id.in_(ctx.organization_ids))
    if organization_id is not None:
        if not ctx.can_access_organization(organization_id):
            raise ForbiddenError("Biometric audit log is outside your organization scope")
        stmt = stmt.where(BiometricAuditLog.organization_id == organization_id)
    stmt = stmt.order_by(BiometricAuditLog.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def overview(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    organization_id: uuid.UUID | None = None,
) -> dict:
    if not (BIOMETRIC_READ_ROLES & ctx.roles):
        raise ForbiddenError("Biometric read permission required")
    if organization_id is not None and not ctx.can_access_organization(organization_id):
        raise ForbiddenError("Biometric overview is outside your organization scope")

    organizations_stmt = select(Organization).where(Organization.deleted_at.is_(None))
    if not ctx.is_super_admin:
        organizations_stmt = organizations_stmt.where(
            Organization.id.in_(ctx.organization_ids)
        )
    if organization_id is not None:
        organizations_stmt = organizations_stmt.where(Organization.id == organization_id)
    organizations = list(
        (await db.scalars(organizations_stmt.order_by(Organization.name))).all()
    )
    organization_ids = [item.id for item in organizations]
    now = utcnow()
    cutoff = now - timedelta(days=30)

    employee_scope = select(Employee.id).where(
        Employee.organization_id.in_(organization_ids or [uuid.UUID(int=0)]),
        Employee.deleted_at.is_(None),
        Employee.status == "active",
        Employee.employment_status == "active",
    )
    if not ({SUPER_ADMIN, HR_ADMIN, AUDITOR} & ctx.roles):
        if ctx.roles & BIOMETRIC_OFFICE_ROLES:
            allowed_offices = ctx.office_ids or ctx.employee_office_ids
            if allowed_offices:
                scoped_offices = select(EmployeeOffice.employee_id).where(
                    EmployeeOffice.organization_id.in_(
                        organization_ids or [uuid.UUID(int=0)]
                    ),
                    EmployeeOffice.office_id.in_(allowed_offices),
                )
                employee_scope = employee_scope.where(Employee.id.in_(scoped_offices))
            else:
                employee_scope = employee_scope.where(literal(False))
        elif SUPERVISOR in ctx.roles and ctx.employee_id:
            employee_scope = employee_scope.where(Employee.manager_id == ctx.employee_id)
        else:
            employee_scope = employee_scope.where(literal(False))

    scoped_employee_ids = select(
        employee_scope.subquery("biometric_employee_scope").c.id
    )
    employee_counts = dict(
        (
            (row.organization_id, int(row.total))
            for row in (
                await db.execute(
                    select(Employee.organization_id, func.count().label("total"))
                    .where(Employee.id.in_(scoped_employee_ids))
                    .group_by(Employee.organization_id)
                )
            ).all()
        )
    )

    profile_counts: dict[uuid.UUID, dict[str, int]] = {}
    profile_rows = await db.execute(
        select(
            BiometricProfile.organization_id,
            BiometricProfile.enrollment_status,
            func.count().label("total"),
        )
        .join(Employee, Employee.id == BiometricProfile.employee_id)
        .where(
            Employee.id.in_(scoped_employee_ids),
            BiometricProfile.deleted_at.is_(None),
        )
        .group_by(BiometricProfile.organization_id, BiometricProfile.enrollment_status)
    )
    for row in profile_rows:
        profile_counts.setdefault(row.organization_id, {})[row.enrollment_status] = int(row.total)

    enrollment_counts: dict[uuid.UUID, dict[str, int]] = {}
    enrollment_rows = await db.execute(
        select(
            FaceEnrollmentSession.organization_id,
            FaceEnrollmentSession.status,
            func.count().label("total"),
        )
        .join(Employee, Employee.id == FaceEnrollmentSession.employee_id)
        .where(Employee.id.in_(scoped_employee_ids))
        .group_by(FaceEnrollmentSession.organization_id, FaceEnrollmentSession.status)
    )
    for row in enrollment_rows:
        enrollment_counts.setdefault(row.organization_id, {})[row.status] = int(row.total)

    template_counts: dict[uuid.UUID, dict[str, int]] = {}
    template_expiry_counts: dict[uuid.UUID, dict[str, int]] = {}
    template_rows = await db.execute(
        select(
            BiometricTemplate.organization_id,
            BiometricTemplate.template_status,
            func.count().label("total"),
            func.sum(
                case(
                    (
                        and_(
                            BiometricTemplate.template_status == "active",
                            BiometricTemplate.expires_at.is_not(None),
                            BiometricTemplate.expires_at < now,
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("past_expiry"),
            func.sum(
                case(
                    (
                        and_(
                            BiometricTemplate.template_status == "active",
                            BiometricTemplate.expires_at.is_(None),
                        ),
                        1,
                    ),
                    else_=0,
                )
            ).label("without_expiry"),
        )
        .join(Employee, Employee.id == BiometricTemplate.employee_id)
        .where(Employee.id.in_(scoped_employee_ids))
        .group_by(BiometricTemplate.organization_id, BiometricTemplate.template_status)
    )
    for row in template_rows:
        template_counts.setdefault(row.organization_id, {})[row.template_status] = int(row.total)
        expiry_counts = template_expiry_counts.setdefault(
            row.organization_id, {"past_expiry": 0, "without_expiry": 0}
        )
        expiry_counts["past_expiry"] += int(row.past_expiry or 0)
        expiry_counts["without_expiry"] += int(row.without_expiry or 0)

    verification_counts: dict[uuid.UUID, dict[str, int]] = {}
    latest_verification: dict[uuid.UUID, datetime] = {}
    attempt_rows = await db.execute(
        select(
            BiometricVerificationAttempt.organization_id,
            BiometricVerificationAttempt.verification_status,
            func.count().label("total"),
            func.max(BiometricVerificationAttempt.created_at).label("latest"),
        )
        .where(
            BiometricVerificationAttempt.organization_id.in_(
                organization_ids or [uuid.UUID(int=0)]
            ),
            BiometricVerificationAttempt.employee_id.in_(scoped_employee_ids),
            BiometricVerificationAttempt.created_at >= cutoff,
        )
        .group_by(
            BiometricVerificationAttempt.organization_id,
            BiometricVerificationAttempt.verification_status,
        )
    )
    for row in attempt_rows:
        verification_counts.setdefault(row.organization_id, {})[
            row.verification_status
        ] = int(row.total)
        previous = latest_verification.get(row.organization_id)
        if previous is None or row.latest > previous:
            latest_verification[row.organization_id] = row.latest

    can_read_audit = bool(BIOMETRIC_AUDIT_ROLES & ctx.roles)
    audit_counts: dict[uuid.UUID, dict[str, int]] = {}
    latest_audit: dict[uuid.UUID, datetime] = {}
    if can_read_audit:
        audit_rows = await db.execute(
            select(
                BiometricAuditLog.organization_id,
                BiometricAuditLog.result,
                func.count().label("total"),
                func.max(BiometricAuditLog.created_at).label("latest"),
            )
            .where(
                BiometricAuditLog.organization_id.in_(
                    organization_ids or [uuid.UUID(int=0)]
                ),
                BiometricAuditLog.created_at >= cutoff,
            )
            .group_by(BiometricAuditLog.organization_id, BiometricAuditLog.result)
        )
        for row in audit_rows:
            audit_counts.setdefault(row.organization_id, {})[row.result] = int(row.total)
            previous = latest_audit.get(row.organization_id)
            if previous is None or row.latest > previous:
                latest_audit[row.organization_id] = row.latest

    raw_health = await model_health(db)
    is_system_admin = SUPER_ADMIN in ctx.roles
    can_review_calibration = bool({SUPER_ADMIN, HR_ADMIN, AUDITOR} & ctx.roles)
    organization_overviews = []
    for organization in organizations:
        employee_total = employee_counts.get(organization.id, 0)
        statuses = profile_counts.get(organization.id, {})
        explicit_not_enrolled = statuses.pop("not_enrolled", 0)
        other_profiles = sum(statuses.values())
        statuses["not_enrolled"] = explicit_not_enrolled + max(
            0, employee_total - explicit_not_enrolled - other_profiles
        )
        attempts_for_org = verification_counts.get(organization.id, {})
        audits_for_org = audit_counts.get(organization.id)
        organization_overviews.append(
            {
                "organization_id": organization.id,
                "organization_name": organization.name,
                "service_type": organization.service_type,
                "organization_status": organization.status,
                "active_employees": employee_total,
                "profile_status_counts": statuses,
                "enrollment_session_counts": enrollment_counts.get(organization.id, {}),
                "template_status_counts": template_counts.get(organization.id, {}),
                "active_templates_past_expiry": template_expiry_counts.get(
                    organization.id, {}
                ).get("past_expiry", 0),
                "active_templates_without_expiry": template_expiry_counts.get(
                    organization.id, {}
                ).get("without_expiry", 0),
                "verification_status_counts_30d": attempts_for_org,
                "verification_attempts_30d": sum(attempts_for_org.values()),
                "last_verification_at": latest_verification.get(organization.id),
                "audit_result_counts_30d": audits_for_org,
                "audit_events_30d": sum(audits_for_org.values()) if audits_for_org is not None else None,
                "last_audit_at": latest_audit.get(organization.id),
            }
        )

    return {
        "as_of": now,
        "period_days": 30,
        "service_health": {
            "status": raw_health["status"],
            "detector_available": raw_health["detector_available"] if is_system_admin else None,
            "recognizer_available": raw_health["recognizer_available"] if is_system_admin else None,
            "encryption_configured": bool(raw_health["encryption_key_versions"]) if is_system_admin else None,
            "threshold_calibrated": (
                raw_health["threshold_calibrated"] if can_review_calibration else None
            ),
        },
        "organizations": organization_overviews,
    }


async def ensure_profile(
    db: AsyncSession, ctx: TenantContext, employee_id: uuid.UUID
) -> BiometricProfile:
    employee = await require_manageable_employee(db, ctx, employee_id)
    profile = await biometrics.get_profile(db, employee.organization_id, employee_id)
    if profile is None:
        profile = BiometricProfile(
            organization_id=employee.organization_id, employee_id=employee_id
        )
        db.add(profile)
        await db.flush()
    return profile


async def assert_template_tenant(
    db: AsyncSession, ctx: TenantContext, template_id: uuid.UUID
) -> BiometricTemplate:
    template = await biometrics.get_template(db, ctx.organization_id, template_id)
    if template is None:
        raise NotFoundError("Biometric template not found")
    if not ctx.can_access_organization(template.organization_id):
        raise ValidationError("Cross-organization biometric access is not allowed")
    return template
