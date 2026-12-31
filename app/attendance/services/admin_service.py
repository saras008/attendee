from datetime import date
from uuid import UUID

from fastapi import Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services import policy_versions
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendancePolicy,
    AttendancePolicyVersion,
    CompanyHoliday,
    Employee,
    LeaveAbsence,
    Office,
)
from app.permissions.context import TenantContext
from app.repositories import base as base_repo
from app.repositories import tenant as tenant_repo
from app.services._utils import snapshot
from app.services.audit_service import log_audit


def _target_organization_id(ctx: TenantContext, requested: UUID | None) -> UUID:
    if requested is None or requested == ctx.organization_id:
        return ctx.organization_id
    if ctx.is_super_admin and requested in ctx.organization_ids:
        return requested
    raise ForbiddenError("Cross-organization access is not allowed")


async def _load_policy(db: AsyncSession, ctx: TenantContext, policy_id: UUID) -> AttendancePolicy:
    policy = await db.scalar(
        select(AttendancePolicy).where(AttendancePolicy.id == policy_id)
    )
    if policy is None:
        raise NotFoundError("Attendance policy not found")
    ctx.assert_org_access(policy.organization_id)
    return policy


async def _validate_office(
    db: AsyncSession, organization_id: UUID, office_id: UUID | None
) -> None:
    if office_id is None:
        return
    office = await db.get(Office, office_id)
    if office is None or office.organization_id != organization_id:
        raise ValidationError("Office does not belong to the target organization")


async def _assert_no_active_overlap(
    db: AsyncSession,
    organization_id: UUID,
    office_id: UUID | None,
    effective_from: date,
    effective_until: date,
    *,
    exclude_id: UUID | None = None,
) -> None:
    """Block a second active policy for the same scope with overlapping dates."""
    stmt = select(AttendancePolicy.id).where(
        AttendancePolicy.organization_id == organization_id,
        AttendancePolicy.status == "active",
        AttendancePolicy.effective_from <= effective_until,
        effective_from <= AttendancePolicy.effective_until,
    )
    if office_id is None:
        stmt = stmt.where(AttendancePolicy.office_id.is_(None))
    else:
        stmt = stmt.where(AttendancePolicy.office_id == office_id)
    if exclude_id is not None:
        stmt = stmt.where(AttendancePolicy.id != exclude_id)
    if await db.scalar(stmt):
        raise ConflictError(
            "An active attendance policy already covers this scope and date range"
        )


async def _attach_office_names(
    db: AsyncSession, policies: list[AttendancePolicy]
) -> None:
    office_ids = {policy.office_id for policy in policies if policy.office_id}
    names: dict[UUID, str] = {}
    if office_ids:
        names = dict(
            (await db.execute(select(Office.id, Office.name).where(Office.id.in_(office_ids)))).all()
        )
    for policy in policies:
        policy.office_name = names.get(policy.office_id) if policy.office_id else None


async def _guard_legacy_write(db, org_id):
    if await db.scalar(select(AttendancePolicyVersion.id).where(
        AttendancePolicyVersion.organization_id == org_id,
        AttendancePolicyVersion.legacy.is_(False),
    ).limit(1)):
        raise ConflictError("Gunakan editor versi dan alur persetujuan kebijakan.")


async def create_policy(
    db: AsyncSession,
    ctx: TenantContext,
    payload,
    *,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> AttendancePolicy:
    org_id = _target_organization_id(ctx, organization_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    await tenant_repo.require_active_organization(db, org_id)
    await policy_versions.lock_organization(db, org_id)
    await _guard_legacy_write(db, org_id)
    await policy_versions.check_code(db, org_id, payload.code.upper())
    await _validate_office(db, org_id, payload.office_id)
    if payload.effective_until < payload.effective_from:
        raise ValidationError("effective_until must be on or after effective_from")
    if payload.status == "active":
        await _assert_no_active_overlap(
            db, org_id, payload.office_id, payload.effective_from, payload.effective_until
        )
    from app.services.independent_review import require_review
    if payload.status == "active":
        await require_review(db, ctx, "Kebijakan kehadiran", payload.code, payload.model_dump(),
                             f"GPS {payload.geofence_required} · biometrik {payload.biometric_required} · liveness {payload.liveness_required}",
                             org=org_id)
    policy = AttendancePolicy(
        organization_id=org_id,
        office_id=payload.office_id,
        name=payload.name,
        code=payload.code.upper(),
        geofence_required=payload.geofence_required,
        biometric_required=payload.biometric_required,
        liveness_required=payload.liveness_required,
        geofence_radius_meters=payload.geofence_radius_meters,
        outside_geofence_action=payload.outside_geofence_action,
        allowed_early_checkin_minutes=payload.allowed_early_checkin_minutes,
        allowed_late_checkin_minutes=payload.allowed_late_checkin_minutes,
        grace_period_minutes=payload.grace_period_minutes,
        allow_offline_submission=payload.allow_offline_submission,
        require_hr_approval=payload.require_hr_approval,
        require_supervisor_approval=payload.require_supervisor_approval,
        overtime_enabled=payload.overtime_enabled,
        overtime_minimum_minutes=payload.overtime_minimum_minutes,
        maximum_daily_work_minutes=payload.maximum_daily_work_minutes,
        allow_multiple_breaks=payload.allow_multiple_breaks,
        maximum_break_minutes=payload.maximum_break_minutes,
        timezone=payload.timezone,
        effective_from=payload.effective_from,
        effective_until=payload.effective_until,
        status=payload.status,
    )
    db.add(policy)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Attendance policy code already exists in this organization") from exc
    await policy_versions.record_legacy(db, policy, "Legacy API creation")
    await _attach_office_names(db, [policy])
    await log_audit(
        db, ctx, action="attendance_policy.created", resource_type="attendance_policy",
        resource_id=policy.id, organization_id=org_id, after=snapshot(policy), request=request,
    )
    return policy


async def list_policies(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    office_id: UUID | None = None,
    status: str | None = None,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> tuple[list[AttendancePolicy], int]:
    stmt = select(AttendancePolicy)
    if not ctx.is_super_admin:
        stmt = stmt.where(AttendancePolicy.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(AttendancePolicy.organization_id == organization_id)
    if office_id:
        stmt = stmt.where(AttendancePolicy.office_id == office_id)
    if status:
        stmt = stmt.where(AttendancePolicy.status == status)
    if search:
        pattern = f"%{search.lower()}%"
        stmt = stmt.where(or_(
            AttendancePolicy.name.ilike(pattern), AttendancePolicy.code.ilike(pattern)
        ))
    columns = {
        "created_at": AttendancePolicy.created_at,
        "updated_at": AttendancePolicy.updated_at,
        "name": AttendancePolicy.name,
        "code": AttendancePolicy.code,
        "effective_from": AttendancePolicy.effective_from,
        "status": AttendancePolicy.status,
    }
    column = columns.get(sort_by, AttendancePolicy.created_at)
    stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc())
    items, total = await base_repo.paginate(db, stmt, page, page_size)
    await _attach_office_names(db, items)
    return items, total


async def get_policy(db: AsyncSession, ctx: TenantContext, policy_id: UUID) -> AttendancePolicy:
    policy = await _load_policy(db, ctx, policy_id)
    await _attach_office_names(db, [policy])
    return policy


async def update_policy(
    db: AsyncSession,
    ctx: TenantContext,
    policy_id: UUID,
    payload,
    *,
    request: Request | None = None,
) -> AttendancePolicy:
    policy = await _load_policy(db, ctx, policy_id)
    ctx.assert_org_manage(policy.organization_id)
    ctx.assert_read_only()
    await policy_versions.lock_organization(db, policy.organization_id)
    await _guard_legacy_write(db, policy.organization_id)
    await db.refresh(policy)
    if payload.code and payload.code.upper() != policy.code.upper():
        raise ConflictError("Policy codes are immutable across versions")
    data = payload.model_dump(exclude_unset=True)
    data.pop("organization_id", None)
    if "outside_geofence_action" in data and data["outside_geofence_action"] is None:
        raise ValidationError("Pilihan penanganan di luar radius wajib diisi.")
    if "code" in data and data["code"]:
        data["code"] = data["code"].upper()
    effective_from = data.get("effective_from", policy.effective_from)
    effective_until = data.get("effective_until", policy.effective_until)
    if effective_until < effective_from:
        raise ValidationError("effective_until must be on or after effective_from")
    if "office_id" in data:
        await _validate_office(db, policy.organization_id, data["office_id"])
    new_status = data.get("status", policy.status)
    if new_status == "active":
        await _assert_no_active_overlap(
            db,
            policy.organization_id,
            data.get("office_id", policy.office_id),
            effective_from,
            effective_until,
            exclude_id=policy.id,
        )
    before = snapshot(policy)
    protected = {"biometric_required", "geofence_required", "liveness_required", "geofence_radius_meters",
                 "outside_geofence_action", "status", "office_id", "effective_from", "effective_until"}
    if protected.intersection(data):
        from app.services.independent_review import require_review
        await require_review(db, ctx, "Ubah kebijakan kehadiran", policy.id, [before, data],
                             ", ".join(sorted(protected.intersection(data))), org=policy.organization_id)
    for key, value in data.items():
        setattr(policy, key, value)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Attendance policy update conflicts with existing data") from exc
    # onupdate=func.now() expires updated_at on flush; refresh before snapshot
    # so audit serialization never triggers a sync lazy-load.
    await _guard_legacy_write(db, policy.organization_id)
    await db.refresh(policy)
    await policy_versions.record_legacy(db, policy, "Legacy API update")
    await _attach_office_names(db, [policy])
    await log_audit(
        db, ctx, action="attendance_policy.updated", resource_type="attendance_policy",
        resource_id=policy.id, organization_id=policy.organization_id,
        before=before, after=snapshot(policy), request=request,
    )
    return policy


async def create_holiday(
    db: AsyncSession,
    ctx: TenantContext,
    payload,
    *,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> CompanyHoliday:
    org_id = _target_organization_id(ctx, organization_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    await tenant_repo.require_active_organization(db, org_id)
    holiday = CompanyHoliday(
        organization_id=org_id,
        holiday_date=payload.holiday_date,
        name=payload.name,
        source=payload.source,
        status=payload.status,
    )
    db.add(holiday)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Holiday already exists for this date and source") from exc
    await log_audit(
        db, ctx, action="company_holiday.created", resource_type="company_holiday",
        resource_id=holiday.id, organization_id=org_id, after=snapshot(holiday), request=request,
    )
    return holiday


async def list_holidays(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> tuple[list[CompanyHoliday], int]:
    stmt = select(CompanyHoliday)
    if not ctx.is_super_admin:
        stmt = stmt.where(CompanyHoliday.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(CompanyHoliday.organization_id == organization_id)
    if date_from:
        stmt = stmt.where(CompanyHoliday.holiday_date >= date_from)
    if date_to:
        stmt = stmt.where(CompanyHoliday.holiday_date <= date_to)
    stmt = stmt.order_by(CompanyHoliday.holiday_date.desc(), CompanyHoliday.created_at.desc())
    return await base_repo.paginate(db, stmt, page, page_size)


async def create_leave_absence(
    db: AsyncSession,
    ctx: TenantContext,
    payload,
    *,
    organization_id: UUID | None = None,
    request: Request | None = None,
) -> LeaveAbsence:
    """Record an already-approved leave from an external HR system.

    This endpoint is an integration interface only: it never approves leave and
    never creates attendance records.
    """
    org_id = _target_organization_id(ctx, organization_id)
    ctx.assert_org_manage(org_id)
    ctx.assert_read_only()
    await tenant_repo.require_active_organization(db, org_id)
    employee = await db.get(Employee, payload.employee_id)
    if employee is None or employee.organization_id != org_id or employee.deleted_at is not None:
        raise ValidationError("Employee does not belong to the target organization")
    if payload.end_date < payload.start_date:
        raise ValidationError("end_date must be on or after start_date")
    absence = LeaveAbsence(
        organization_id=org_id,
        employee_id=payload.employee_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        leave_type=payload.leave_type,
        source=payload.source,
        external_reference=payload.external_reference,
        status=payload.status,
    )
    db.add(absence)
    try:
        await db.flush()
    except IntegrityError as exc:
        raise ConflictError("Leave absence already exists for this external reference") from exc
    await log_audit(
        db, ctx, action="leave_absence.imported", resource_type="leave_absence",
        resource_id=absence.id, organization_id=org_id, after=snapshot(absence), request=request,
    )
    return absence


async def list_leave_absences(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    organization_id: UUID | None = None,
    employee_id: UUID | None = None,
    status: str | None = None,
) -> tuple[list[LeaveAbsence], int]:
    stmt = select(LeaveAbsence)
    if not ctx.is_super_admin:
        stmt = stmt.where(LeaveAbsence.organization_id.in_(ctx.organization_ids))
    if organization_id:
        ctx.assert_org_access(organization_id)
        stmt = stmt.where(LeaveAbsence.organization_id == organization_id)
    if employee_id:
        stmt = stmt.where(LeaveAbsence.employee_id == employee_id)
    if status:
        stmt = stmt.where(LeaveAbsence.status == status)
    stmt = stmt.order_by(LeaveAbsence.start_date.desc(), LeaveAbsence.created_at.desc())
    return await base_repo.paginate(db, stmt, page, page_size)
