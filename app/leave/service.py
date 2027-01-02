from datetime import date
from uuid import UUID

from fastapi import Request
from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.services._common import require_self_employee, utcnow
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.leave.schemas import LeaveRequestResponse
from app.models.entities import (
    CommandNotification,
    CompanyHoliday,
    Employee,
    EmployeeOffice,
    LeaveAbsence,
    LeaveRequest,
    Office,
    Organization,
)
from app.permissions.context import DIRECT_REPORT_REVIEW_ROLES, TenantContext
from app.services.audit_service import log_audit

ANNUAL_LEAVE_QUOTA_DAYS = 12
LEAVE_TYPES = [
    {"code": "annual", "name": "Cuti tahunan", "annual_quota_days": ANNUAL_LEAVE_QUOTA_DAYS},
    {"code": "sick", "name": "Sakit", "annual_quota_days": None},
    {"code": "permission", "name": "Izin", "annual_quota_days": None},
]
ACTIVE_STATUSES = ("pending", "approved")


def annual_quota_for(employee: Employee, year: int) -> int:
    """Full quota unless the employee was hired during `year`; then prorate by remaining days (rounded down)."""
    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)
    hire_date = employee.hire_date
    if hire_date is None or hire_date < year_start:
        return ANNUAL_LEAVE_QUOTA_DAYS
    if hire_date > year_end:
        return 0
    remaining_days = (year_end - hire_date).days + 1
    return ANNUAL_LEAVE_QUOTA_DAYS * remaining_days // ((year_end - year_start).days + 1)


async def _employee_today(db: AsyncSession, organization_id: UUID, employee_id: UUID) -> date:
    organization = await db.get(Organization, organization_id)
    if organization is None:
        raise NotFoundError("Organization not found")
    timezone = await db.scalar(
        select(Office.timezone)
        .join(EmployeeOffice, EmployeeOffice.office_id == Office.id)
        .where(
            EmployeeOffice.employee_id == employee_id,
            EmployeeOffice.organization_id == organization_id,
            EmployeeOffice.is_primary.is_(True),
            Office.organization_id == organization_id,
            Office.deleted_at.is_(None),
        )
    )
    return utcnow().astimezone(local_zone(timezone, local_zone(organization.timezone))).date()


def _days_in_year(start: date, end: date, year: int) -> int:
    first = max(start, date(year, 1, 1))
    last = min(end, date(year, 12, 31))
    return max(0, (last - first).days + 1)


async def _annual_usage(db: AsyncSession, ctx: TenantContext, employee_id: UUID, year: int) -> dict[str, int]:
    rows = await db.execute(
        select(LeaveRequest.status, LeaveRequest.start_date, LeaveRequest.end_date).where(
            LeaveRequest.organization_id == ctx.organization_id,
            LeaveRequest.employee_id == employee_id,
            LeaveRequest.leave_type == "annual",
            LeaveRequest.status.in_(ACTIVE_STATUSES),
            LeaveRequest.end_date >= date(year, 1, 1),
            LeaveRequest.start_date <= date(year, 12, 31),
        )
    )
    usage = {"pending": 0, "approved": 0}
    for status, start, end in rows:
        usage[status] += _days_in_year(start, end, year)
    return usage


async def get_balance(db: AsyncSession, ctx: TenantContext, year: int | None) -> dict:
    employee = await require_self_employee(db, ctx)
    target_year = year or (await _employee_today(db, ctx.organization_id, employee.id)).year
    quota = annual_quota_for(employee, target_year)
    usage = await _annual_usage(db, ctx, employee.id, target_year)
    used = usage.get("approved", 0)
    pending = usage.get("pending", 0)
    hire_date = employee.hire_date
    quota_basis = (
        "employment_not_started" if hire_date and hire_date.year > target_year
        else "prorated" if hire_date and hire_date > date(target_year, 1, 1)
        else "full_year"
    )
    return {
        "year": target_year,
        "annual_quota_days": quota,
        "used_days": used,
        "pending_days": pending,
        "remaining_days": max(quota - used - pending, 0),
        "quota_basis": quota_basis,
    }


async def _assert_no_overlap(db: AsyncSession, ctx: TenantContext, employee_id: UUID, start: date, end: date) -> None:
    stmt = select(LeaveRequest.id).where(
        LeaveRequest.organization_id == ctx.organization_id,
        LeaveRequest.employee_id == employee_id,
        LeaveRequest.status.in_(ACTIVE_STATUSES),
        LeaveRequest.start_date <= end,
        LeaveRequest.end_date >= start,
    )
    if (await db.execute(stmt.limit(1))).scalar_one_or_none() is not None:
        raise ConflictError("Leave request overlaps an existing pending or approved leave")


async def create_request(db: AsyncSession, ctx: TenantContext, payload, request: Request | None = None) -> LeaveRequest:
    ctx.assert_read_only()
    employee = await require_self_employee(db, ctx)
    # Serialize quota and overlap checks for submissions on the same account.
    await db.scalar(select(Employee.id).where(Employee.id == employee.id).with_for_update())
    days = (payload.end_date - payload.start_date).days + 1
    if payload.leave_type == "annual":
        for year in range(payload.start_date.year, payload.end_date.year + 1):
            quota = annual_quota_for(employee, year)
            usage = await _annual_usage(db, ctx, employee.id, year)
            remaining = quota - usage["approved"] - usage["pending"]
            if _days_in_year(payload.start_date, payload.end_date, year) > remaining:
                raise ValidationError(f"Sisa cuti tahunan {year} hanya {max(remaining, 0)} hari.")
    await _assert_no_overlap(db, ctx, employee.id, payload.start_date, payload.end_date)
    leave = LeaveRequest(
        organization_id=ctx.organization_id,
        employee_id=employee.id,
        leave_type=payload.leave_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        days=days,
        reason=payload.reason,
        status="pending",
    )
    db.add(leave)
    await db.flush()
    await log_audit(
        db, ctx, action="leave_request.created", resource_type="leave_request",
        resource_id=leave.id, organization_id=ctx.organization_id,
        after={"leave_type": leave.leave_type, "days": days}, request=request,
    )
    office_id = await db.scalar(
        select(EmployeeOffice.office_id)
        .where(
            EmployeeOffice.employee_id == employee.id,
            EmployeeOffice.organization_id == leave.organization_id,
            EmployeeOffice.is_primary.is_(True),
        )
        .limit(1)
    )
    db.add(CommandNotification(
        organization_id=leave.organization_id,
        office_id=office_id,
        notification_type="leave_request",
        priority="normal",
        title="Pengajuan cuti baru",
        body=(
            f"{employee.full_name} mengajukan {leave.leave_type} "
            f"pada {leave.start_date.isoformat()} sampai {leave.end_date.isoformat()}."
        ),
        resource_type="leave_request",
        resource_id=leave.id,
        payload={
            "leave_request_id": str(leave.id),
            "employee_id": str(employee.id),
            "status": "pending",
            "review_stage": "supervisor",
        },
    ))
    return leave


async def _can_review(db: AsyncSession, ctx: TenantContext, leave: LeaveRequest) -> bool:
    """HR can read organization requests; line reviewers can read direct reports."""
    if ctx.can_manage_organization(leave.organization_id):
        return True
    if ctx.roles & DIRECT_REPORT_REVIEW_ROLES and ctx.employee_id:
        manager_id = await db.scalar(select(Employee.manager_id).where(
            Employee.id == leave.employee_id, Employee.organization_id == leave.organization_id,
        ))
        return manager_id == ctx.employee_id
    return False


async def _load_for_read(
    db: AsyncSession, ctx: TenantContext, request_id: UUID, *, lock: bool = False,
) -> LeaveRequest:
    stmt = select(LeaveRequest).where(
        LeaveRequest.id == request_id, LeaveRequest.organization_id == ctx.organization_id,
    )
    leave = await db.scalar(stmt.with_for_update().execution_options(populate_existing=True) if lock else stmt)
    if leave is None:
        raise NotFoundError("Leave request not found")
    if ctx.employee_id == leave.employee_id:
        return leave
    if not await _can_review(db, ctx, leave):
        raise ForbiddenError("Leave request is outside your scope")
    return leave


async def list_requests(
    db: AsyncSession, ctx: TenantContext, *, status: str | None,
    employee_id: UUID | None, review_stage: str | None = None,
    offset: int = 0, limit: int = 200,
) -> list[LeaveRequest]:
    stmt = select(LeaveRequest).where(LeaveRequest.organization_id == ctx.organization_id)
    if status:
        stmt = stmt.where(LeaveRequest.status == status)
    if employee_id:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)
    if review_stage:
        stmt = stmt.where(LeaveRequest.status == "pending")
        stmt = stmt.where(
            LeaveRequest.supervisor_reviewed_at.is_(None) if review_stage == "supervisor"
            else LeaveRequest.supervisor_reviewed_at.is_not(None)
        )
    if not ctx.can_manage_organization(ctx.organization_id):
        conditions = []
        if ctx.employee_id:
            conditions.append(LeaveRequest.employee_id == ctx.employee_id)
        if ctx.roles & DIRECT_REPORT_REVIEW_ROLES and ctx.employee_id:
            direct_reports = select(Employee.id).where(
                Employee.manager_id == ctx.employee_id, Employee.organization_id == ctx.organization_id,
            )
            conditions.append(LeaveRequest.employee_id.in_(direct_reports))
        if not conditions:
            raise ForbiddenError("Leave requests are not available for this account")
        stmt = stmt.where(or_(*conditions))
    rows = await db.execute(stmt.order_by(LeaveRequest.created_at.desc(), LeaveRequest.id.desc()).offset(offset).limit(limit))
    return list(rows.scalars().all())


def _review_stage(leave: LeaveRequest) -> str | None:
    if leave.status != "pending":
        return None
    return "hr" if leave.supervisor_reviewed_at is not None else "supervisor"


def _can_decide(ctx: TenantContext, leave: LeaveRequest, manager_id: UUID | None) -> bool:
    if ctx.is_auditor or ctx.is_client_viewer or ctx.employee_id == leave.employee_id:
        return False
    if _review_stage(leave) == "supervisor":
        return bool(ctx.roles & DIRECT_REPORT_REVIEW_ROLES and ctx.employee_id and ctx.employee_id == manager_id)
    if _review_stage(leave) == "hr":
        return ctx.can_manage_organization(leave.organization_id) and ctx.user.id != leave.supervisor_reviewed_by
    return False


def _cancellable(leave: LeaveRequest, today: date) -> bool:
    return leave.status == "pending" or (leave.status == "approved" and leave.start_date > today)


def can_receive(ctx, leave):
    return (
        leave.leave_type == "sick"
        and leave.status in ACTIVE_STATUSES
        and not leave.sick_received_at
        and ctx.employee_id != leave.employee_id
        and not ctx.is_auditor
        and not ctx.is_client_viewer
        and (ctx.is_super_admin or any(
            grant.name == "hr_admin" and grant.organization_id == leave.organization_id
            and not grant.office_id for grant in ctx.grants
        ))
    )


async def receive_sick_proof(db, ctx, request_id, request):
    ctx.assert_read_only()
    leave = await _load_for_read(db, ctx, request_id, lock=True)
    if not can_receive(ctx, leave):
        raise ForbiddenError("Penerimaan bukti tidak tersedia")
    leave.sick_received_at = utcnow()
    await log_audit(
        db, ctx, action="leave_request.proof_received", resource_type="leave_request",
        resource_id=leave.id, organization_id=leave.organization_id, request=request,
        after={"received": True},
    )
    await db.flush()
    return leave


async def request_responses(db: AsyncSession, ctx: TenantContext, leaves: list[LeaveRequest]) -> list[LeaveRequestResponse]:
    employee_ids = {leave.employee_id for leave in leaves}
    if not employee_ids:
        return []
    rows = (await db.execute(select(Employee.id, Employee.full_name, Employee.manager_id).where(
        Employee.organization_id == ctx.organization_id,
        Employee.id.in_(employee_ids),
    ))).all()
    employees = {row.id: row for row in rows}
    # Only the requester can cancel. Resolve their local date once for the entire list.
    today = (
        await _employee_today(db, ctx.organization_id, ctx.employee_id)
        if ctx.employee_id in employee_ids else None
    )
    return [
        LeaveRequestResponse.model_validate(leave).model_copy(update={
            "employee_name": employee.full_name if employee else None,
            "review_stage": _review_stage(leave),
            "can_receive_sick_proof": can_receive(ctx, leave),
            "can_decide": _can_decide(ctx, leave, employee.manager_id if employee else None),
            "can_cancel": today is not None and leave.employee_id == ctx.employee_id and _cancellable(leave, today),
            "is_own_request": leave.employee_id == ctx.employee_id,
            "has_supervisor": bool(employee and employee.manager_id),
        })
        for leave in leaves
        for employee in [employees.get(leave.employee_id)]
    ]


async def get_request(db: AsyncSession, ctx: TenantContext, request_id: UUID) -> LeaveRequest:
    return await _load_for_read(db, ctx, request_id)


async def cancel_request(db: AsyncSession, ctx: TenantContext, request_id: UUID, request: Request | None = None) -> LeaveRequest:
    ctx.assert_read_only()
    leave = await _load_for_read(db, ctx, request_id, lock=True)
    if leave.employee_id != ctx.employee_id:
        raise ForbiddenError("Only the requesting employee can cancel this leave request")
    today = await _employee_today(db, ctx.organization_id, leave.employee_id)
    if not _cancellable(leave, today):
        raise ConflictError(f"Leave request in status '{leave.status}' cannot be cancelled")
    previous = leave.status
    leave.status = "cancelled"
    leave.updated_at = utcnow()
    if leave.leave_absence_id is not None:
        absence = await db.get(LeaveAbsence, leave.leave_absence_id)
        if absence is not None:
            absence.status = "cancelled"
    await db.flush()
    await log_audit(
        db, ctx, action="leave_request.cancelled", resource_type="leave_request",
        resource_id=leave.id, organization_id=ctx.organization_id,
        before={"status": previous}, after={"status": "cancelled"}, request=request,
    )
    return leave


async def _decide(db: AsyncSession, ctx: TenantContext, request_id: UUID, decision: str, note: str | None, request: Request | None) -> LeaveRequest:
    ctx.assert_read_only()
    leave = await _load_for_read(db, ctx, request_id, lock=True)
    if leave.employee_id == ctx.employee_id:
        raise ForbiddenError("Employees cannot approve or reject their own leave requests")
    if leave.status != "pending":
        raise ConflictError(f"Leave request in status '{leave.status}' cannot be {decision}")
    stage = _review_stage(leave)
    employee = await db.get(Employee, leave.employee_id)
    if not _can_decide(ctx, leave, employee.manager_id if employee else None):
        if stage == "supervisor" and ctx.can_manage_organization(leave.organization_id):
            raise ConflictError("The direct supervisor must review this request before HR")
        raise ForbiddenError("This leave request requires a decision by the authorized reviewer for its current stage")
    now = utcnow()
    if stage == "supervisor":
        leave.supervisor_reviewed_by = ctx.user.id
        leave.supervisor_reviewed_at = now
        leave.supervisor_note = note
        if decision == "approved":
            leave.updated_at = now
            await db.execute(update(CommandNotification).where(
                CommandNotification.organization_id == leave.organization_id,
                CommandNotification.resource_type == "leave_request",
                CommandNotification.resource_id == leave.id,
                CommandNotification.notification_type == "leave_request",
            ).values(
                title="Pengajuan cuti menunggu HRD",
                payload={"leave_request_id": str(leave.id), "employee_id": str(leave.employee_id),
                         "status": "pending", "review_stage": "hr"},
                acknowledged_at=None,
                acknowledged_by=None,
            ))
            await db.flush()
            await log_audit(
                db, ctx, action="leave_request.supervisor_approved", resource_type="leave_request",
                resource_id=leave.id, organization_id=leave.organization_id,
                before={"review_stage": "supervisor"}, after={"review_stage": "hr"}, request=request,
            )
            return leave
    if decision == "approved":
        absence = LeaveAbsence(
            organization_id=leave.organization_id,
            employee_id=leave.employee_id,
            start_date=leave.start_date,
            end_date=leave.end_date,
            leave_type="approved_leave",
            source="leave_request",
            external_reference=str(leave.id),
            status="approved",
        )
        db.add(absence)
        await db.flush()
        leave.leave_absence_id = absence.id
    leave.status = decision
    leave.decided_by = ctx.user.id
    leave.decided_at = now
    leave.decision_note = note
    leave.updated_at = now
    await db.flush()
    await log_audit(
        db, ctx, action=f"leave_request.{decision}", resource_type="leave_request",
        resource_id=leave.id, organization_id=leave.organization_id,
        before={"status": "pending", "review_stage": stage}, after={"status": decision}, request=request,
    )
    await db.execute(
        update(CommandNotification)
        .where(
            CommandNotification.resource_type == "leave_request",
            CommandNotification.resource_id == leave.id,
            CommandNotification.notification_type == "leave_request",
            CommandNotification.acknowledged_at.is_(None),
        )
        .values(acknowledged_by=ctx.user.id, acknowledged_at=now)
    )
    office_id = await db.scalar(
        select(EmployeeOffice.office_id)
        .where(
            EmployeeOffice.employee_id == leave.employee_id,
            EmployeeOffice.organization_id == leave.organization_id,
            EmployeeOffice.is_primary.is_(True),
        )
        .limit(1)
    )
    decision_label = "disetujui" if decision == "approved" else "ditolak"
    db.add(CommandNotification(
        organization_id=leave.organization_id,
        office_id=office_id,
        notification_type="leave_decision",
        priority="normal",
        title=f"Pengajuan cuti {decision_label}",
        body=(
            f"Pengajuan cuti {employee.full_name if employee else ''} "
            f"telah {decision_label}."
        ).strip(),
        resource_type="leave_request",
        resource_id=leave.id,
        payload={
            "leave_request_id": str(leave.id),
            "employee_id": str(leave.employee_id),
            "status": decision,
        },
    ))
    return leave


async def approve_request(db: AsyncSession, ctx: TenantContext, request_id: UUID, note: str | None, request: Request | None = None) -> LeaveRequest:
    return await _decide(db, ctx, request_id, "approved", note, request)


async def reject_request(db: AsyncSession, ctx: TenantContext, request_id: UUID, note: str | None, request: Request | None = None) -> LeaveRequest:
    return await _decide(db, ctx, request_id, "rejected", note, request)


async def list_holidays(db: AsyncSession, ctx: TenantContext, *, start_date: date | None, end_date: date | None) -> list[CompanyHoliday]:
    stmt = select(CompanyHoliday).where(
        CompanyHoliday.organization_id == ctx.organization_id,
        CompanyHoliday.status == "active",
    )
    if start_date:
        stmt = stmt.where(CompanyHoliday.holiday_date >= start_date)
    if end_date:
        stmt = stmt.where(CompanyHoliday.holiday_date <= end_date)
    rows = await db.execute(stmt.order_by(CompanyHoliday.holiday_date.asc()).limit(366))
    return list(rows.scalars().all())
