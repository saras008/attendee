from datetime import date, datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import can_read_all
from app.biometrics.services._common import require_self_employee
from app.core.exceptions import ForbiddenError, ValidationError
from app.models.entities import (
    AttendanceApproval, AttendanceAuditLog, AttendanceEvent, AttendanceException,
    AttendanceRecord, AttendanceSyncBatch, Employee, EmployeeDailyShift, EmployeeOffice,
    Office, Organization, Shift, ShiftScheduleWeek,
)
from app.permissions.context import CLIENT_VIEWER, OFFICE_SCOPED_MANAGEMENT_ROLES, TenantContext
from app.repositories.base import paginate


def _overview_record_metrics():
    return [
        func.count(AttendanceRecord.id).label("records"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "present", 1), else_=0)), 0).label("present"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "late", 1), else_=0)), 0).label("late"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "absent", 1), else_=0)), 0).label("absent"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "pending_review", 1), else_=0)), 0).label("pending_review"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "rejected", 1), else_=0)), 0).label("rejected"),
        func.coalesce(func.sum(case((AttendanceRecord.attendance_status == "corrected", 1), else_=0)), 0).label("corrected"),
        func.coalesce(func.sum(AttendanceRecord.actual_work_minutes), 0).label("total_work_minutes"),
        func.coalesce(func.sum(AttendanceRecord.overtime_minutes), 0).label("total_overtime_minutes"),
        func.coalesce(func.sum(case((
            AttendanceRecord.actual_check_in.is_not(None)
            & AttendanceRecord.actual_check_out.is_(None)
            & AttendanceRecord.attendance_status.notin_(("rejected", "cancelled")),
            1,
        ), else_=0)), 0).label("missing_checkouts"),
    ]


async def attendance_overview(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    date_from: date,
    date_to: date,
) -> dict:
    if ctx.is_client_viewer:
        raise ForbiddenError("Client users must use the contract-scoped client portal")
    if date_to < date_from:
        raise ValidationError("date_to must not precede date_from")
    if (date_to - date_from).days > 92:
        raise ValidationError("Attendance overview range must not exceed 92 days")

    from app.phase6.services import scoped_employee_ids

    organizations_stmt = select(Organization.id, Organization.name).where(
        Organization.deleted_at.is_(None)
    )
    if not ctx.is_super_admin:
        organizations_stmt = organizations_stmt.where(
            Organization.id.in_(ctx.organization_ids)
        )
    organizations = (await db.execute(organizations_stmt.order_by(Organization.name))).all()
    organization_ids = [row.id for row in organizations]

    employee_scope = select(Employee.id).where(
        Employee.id.in_(scoped_employee_ids(ctx)),
        Employee.organization_id.in_(organization_ids),
        Employee.deleted_at.is_(None),
    )
    record_filters = [
        AttendanceRecord.organization_id.in_(organization_ids),
        AttendanceRecord.employee_id.in_(employee_scope),
        AttendanceRecord.attendance_date >= date_from,
        AttendanceRecord.attendance_date <= date_to,
    ]
    if ctx.roles & OFFICE_SCOPED_MANAGEMENT_ROLES:
        allowed_office_ids = ctx.office_ids or ctx.employee_office_ids
        record_filters.append(
            AttendanceRecord.office_id.in_(allowed_office_ids)
            if allowed_office_ids
            else AttendanceRecord.id.is_(None)
        )

    row = (
        await db.execute(select(*_overview_record_metrics()).where(*record_filters))
    ).one()

    trend_rows = (
        await db.execute(
            select(AttendanceRecord.attendance_date, *_overview_record_metrics())
            .where(*record_filters)
            .group_by(AttendanceRecord.attendance_date)
            .order_by(AttendanceRecord.attendance_date)
        )
    ).mappings().all()

    organization_rows = (
        await db.execute(
            select(Organization.id, Organization.name, *_overview_record_metrics())
            .join(AttendanceRecord, AttendanceRecord.organization_id == Organization.id)
            .where(*record_filters, Organization.deleted_at.is_(None))
            .group_by(Organization.id, Organization.name)
            .order_by(Organization.name)
        )
    ).mappings().all()
    office_rows = (
        await db.execute(
            select(Office.id, Office.name, *_overview_record_metrics())
            .join(
                AttendanceRecord,
                (AttendanceRecord.office_id == Office.id)
                & (AttendanceRecord.organization_id == Office.organization_id),
            )
            .where(*record_filters, Office.deleted_at.is_(None))
            .group_by(Office.id, Office.name)
            .order_by(Office.name)
        )
    ).mappings().all()

    action_filters = [
        AttendanceRecord.organization_id.in_(organization_ids),
        AttendanceRecord.employee_id.in_(employee_scope),
    ]
    if ctx.roles & OFFICE_SCOPED_MANAGEMENT_ROLES:
        allowed_office_ids = ctx.office_ids or ctx.employee_office_ids
        action_filters.append(
            AttendanceRecord.office_id.in_(allowed_office_ids)
            if allowed_office_ids
            else AttendanceRecord.id.is_(None)
        )
    pending_approvals = int(
        await db.scalar(
            select(func.count(AttendanceRecord.id)).where(
                *action_filters,
                or_(
                    AttendanceRecord.approval_status == "pending",
                    AttendanceRecord.attendance_status == "pending_review",
                ),
            )
        )
    )
    open_exceptions = int(
        await db.scalar(
            select(func.count(AttendanceException.id)).where(
                AttendanceException.organization_id.in_(organization_ids),
                AttendanceException.employee_id.in_(employee_scope),
                AttendanceException.status == "open",
            )
        )
        or 0
    )
    sync_batches_attention = int(
        await db.scalar(
            select(func.count(AttendanceSyncBatch.id)).where(
                AttendanceSyncBatch.organization_id.in_(organization_ids),
                AttendanceSyncBatch.employee_id.in_(employee_scope),
                AttendanceSyncBatch.processing_status.in_(("processing", "partial", "failed")),
            )
        )
        or 0
    )

    def group_payload(group_row) -> dict:
        return {
            "id": group_row.id,
            "name": group_row.name,
            "records": int(group_row.records or 0),
            "present": int(group_row.present or 0),
            "late": int(group_row.late or 0),
            "absent": int(group_row.absent or 0),
            "pending_review": int(group_row.pending_review or 0),
            "rejected": int(group_row.rejected or 0),
        }

    scheduled = awaiting_start = None
    generated_at = datetime.now(timezone.utc)
    if date_from == date_to:
        schedules = select(
            EmployeeDailyShift.employee_id, Shift.start_time, Office.timezone
        ).join(Shift, and_(
            EmployeeDailyShift.includes_shift(Shift.id),
            Shift.organization_id == EmployeeDailyShift.organization_id,
        )).join(EmployeeOffice, and_(
            EmployeeOffice.office_id == Shift.office_id,
            EmployeeOffice.employee_id == EmployeeDailyShift.employee_id,
            EmployeeOffice.organization_id == EmployeeDailyShift.organization_id,
            EmployeeOffice.is_primary.is_(True),
        )).join(ShiftScheduleWeek, and_(
            ShiftScheduleWeek.organization_id == EmployeeDailyShift.organization_id,
            ShiftScheduleWeek.office_id == EmployeeOffice.office_id,
            ShiftScheduleWeek.week_start == date_from - timedelta(days=date_from.weekday()),
            ShiftScheduleWeek.status == "published",
        )).join(Office, Office.id == Shift.office_id).where(
            EmployeeDailyShift.employee_id.in_(employee_scope),
            EmployeeDailyShift.work_date == date_from,
        )
        if ctx.roles & OFFICE_SCOPED_MANAGEMENT_ROLES:
            schedules = schedules.where(EmployeeOffice.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
        daily_shifts = (await db.execute(schedules)).all()
        if daily_shifts:
            started_ids = set((await db.scalars(select(AttendanceRecord.employee_id).where(
                *record_filters, AttendanceRecord.actual_check_in.is_not(None),
                AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
            ))).all())
            scheduled = len({shift.employee_id for shift in daily_shifts})
            future_ids = set()
            for shift in daily_shifts:
                try:
                    local_start = datetime.combine(date_from, shift.start_time, ZoneInfo(shift.timezone))
                except (TypeError, ValueError, ZoneInfoNotFoundError):
                    continue
                if local_start > generated_at and shift.employee_id not in started_ids:
                    future_ids.add(shift.employee_id)
            awaiting_start = len(future_ids)

    return {
        "date_from": date_from,
        "date_to": date_to,
        "generated_at": generated_at,
        "published_scheduled": scheduled,
        "shift_not_started": awaiting_start,
        **{
            key: int(getattr(row, key) or 0)
            for key in (
                "records", "present", "late", "absent", "pending_review",
                "rejected", "corrected", "missing_checkouts",
                "total_work_minutes", "total_overtime_minutes",
            )
        },
        "pending_approvals": pending_approvals,
        "open_exceptions": open_exceptions,
        "sync_batches_attention": sync_batches_attention,
        "trends": [
            {
                "date": trend.attendance_date,
                "label": trend.attendance_date.strftime("%d %b"),
                "present": int(trend.present or 0),
                "late": int(trend.late or 0),
                "absent": int(trend.absent or 0),
                "pending_review": int(trend.pending_review or 0),
            }
            for trend in trend_rows
        ],
        "organizations": [group_payload(item) for item in organization_rows],
        "offices": [group_payload(item) for item in office_rows],
    }


async def list_exceptions(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    employee_id: UUID | None = None,
    code: str | None = None,
    status: str | None = None,
) -> tuple[list[AttendanceException], int]:
    stmt = select(AttendanceException).where(
        AttendanceException.organization_id == ctx.organization_id
    )
    if not can_read_all(ctx):
        if employee_id:
            if ctx.employee_id == employee_id:
                stmt = stmt.where(AttendanceException.employee_id == employee_id)
            else:
                target = await db.get(Employee, employee_id)
                if target is None or target.organization_id != ctx.organization_id:
                    raise ForbiddenError("Attendance exceptions are outside your scope")
                from app.repositories.tenant import employee_office_ids

                office_ids = await employee_office_ids(db, employee_id)
                if not ctx.can_access_employee(
                    target.organization_id, target.id, target.manager_id, office_ids
                ):
                    raise ForbiddenError("Attendance exceptions are outside your scope")
                stmt = stmt.where(AttendanceException.employee_id == employee_id)
        else:
            employee = await require_self_employee(db, ctx)
            stmt = stmt.where(AttendanceException.employee_id == employee.id)
    elif employee_id:
        stmt = stmt.where(AttendanceException.employee_id == employee_id)
    if code:
        stmt = stmt.where(AttendanceException.code == code)
    if status:
        stmt = stmt.where(AttendanceException.status == status)
    stmt = stmt.order_by(AttendanceException.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def list_events(
    db: AsyncSession, ctx: TenantContext, *, attendance_id: UUID | None = None,
    page: int, page_size: int,
) -> tuple[list[AttendanceEvent], int]:
    stmt = select(AttendanceEvent).where(AttendanceEvent.organization_id == ctx.organization_id)
    if not can_read_all(ctx):
        if attendance_id:
            from app.attendance.repositories import get_record
            await get_record(db, ctx, attendance_id)
        else:
            from app.phase6.services import scoped_employee_ids
            scope = scoped_employee_ids(ctx)
            if scope is not None:
                stmt = stmt.where(AttendanceEvent.employee_id.in_(scope))
            else:
                employee = await require_self_employee(db, ctx)
                stmt = stmt.where(AttendanceEvent.employee_id == employee.id)
    if attendance_id:
        stmt = stmt.where(AttendanceEvent.attendance_record_id == attendance_id)
    stmt = stmt.order_by(AttendanceEvent.event_timestamp.desc())
    return await paginate(db, stmt, page, page_size)


async def list_audit(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int
) -> tuple[list[AttendanceAuditLog], int]:
    if not can_read_all(ctx):
        raise ForbiddenError("Attendance audit history requires administrative access")
    stmt = select(AttendanceAuditLog).where(
        AttendanceAuditLog.organization_id == ctx.organization_id
    ).order_by(AttendanceAuditLog.created_at.desc())
    return await paginate(db, stmt, page, page_size)


async def approval_history(
    db: AsyncSession, ctx: TenantContext, *, attendance_id: UUID
) -> list[AttendanceApproval]:
    stmt = select(AttendanceApproval).where(
        AttendanceApproval.organization_id == ctx.organization_id,
        AttendanceApproval.attendance_record_id == attendance_id,
    ).order_by(AttendanceApproval.created_at.asc())
    return list((await db.scalars(stmt)).all())
