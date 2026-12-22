from datetime import date, datetime, time, timedelta
from math import ceil
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ForbiddenError
from app.models.entities import AttendanceEvent, AttendanceRecord, Employee, EmployeeOffice, LeaveRequest, Office, Organization
from app.permissions.context import AUDITOR, DIRECT_REPORT_REVIEW_ROLES, HR_ADMIN, TenantContext
from app.phase6.services import accessible_organization_ids, scoped_employee_ids
from app.phase6.summary_roster import counts, roster_coverage

JAKARTA = ZoneInfo("Asia/Jakarta")
STATUS_KEYS = {1: "present", 2: "late", 3: "pending_review"}


async def summary(
    db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None, days: int,
    organization_id: UUID | None = None, service_line: str | None = None,
    activity_page: int | None = None,
) -> dict:
    if ctx.is_client_viewer:
        raise ForbiddenError("Client users must use the contract-scoped client portal")

    generated_at = datetime.now(JAKARTA)
    snapshot = generated_at.date()
    start = snapshot - timedelta(days=days - 1)
    previous_start = start - timedelta(days=days)
    offices_stmt = select(Office.id, Office.name, Office.organization_id).where(Office.deleted_at.is_(None))
    organizations = accessible_organization_ids(ctx)
    if organizations is not None:
        offices_stmt = offices_stmt.where(Office.organization_id.in_(organizations))
    if not ctx.is_super_admin and not ctx.roles.intersection({HR_ADMIN, AUDITOR}):
        offices_stmt = offices_stmt.where(Office.id.in_(ctx.office_ids or ctx.employee_office_ids))
    offices = await db.execute(offices_stmt.order_by(Office.name, Office.id))
    permitted_sites = [{"id": row.id, "name": row.name, "organization_id": row.organization_id} for row in offices]
    org_query = select(Organization.id, Organization.name).where(Organization.deleted_at.is_(None))
    if organizations is not None:
        org_query = org_query.where(Organization.id.in_(organizations))
    if not ctx.is_super_admin and not ctx.roles.intersection({HR_ADMIN, AUDITOR}):
        org_query = org_query.where(Organization.id.in_({site["organization_id"] for site in permitted_sites}))
    organization_options = [{"id": row.id, "name": row.name} for row in
                            await db.execute(org_query.order_by(Organization.name, Organization.id))]
    if organization_id and organization_id not in {row["id"] for row in organization_options}:
        raise ForbiddenError("Organization is outside your scope")
    all_sites = [site for site in permitted_sites if not organization_id or site["organization_id"] == organization_id]
    allowed_ids = {site["id"] for site in all_sites}
    if office_id is not None and office_id not in allowed_ids:
        raise ForbiddenError("Office is outside your scope")

    site_ids = {office_id} if office_id is not None else allowed_ids
    employee_scope = scoped_employee_ids(ctx)
    employee_conditions = [Employee.id.in_(employee_scope)]
    if organization_id:
        employee_conditions.append(Employee.organization_id == organization_id)
    if service_line:
        employee_conditions.append(Employee.service_line == service_line)
    workforce_scope = select(Employee.id).where(*employee_conditions)
    employee_scope = workforce_scope
    if office_id is not None:
        employee_scope = select(EmployeeOffice.employee_id).where(
            EmployeeOffice.office_id == office_id, EmployeeOffice.employee_id.in_(employee_scope),
        )

    employment = (await db.execute(
        select(Employee.employment_status, func.count())
        .where(Employee.id.in_(employee_scope)).group_by(Employee.employment_status)
        .order_by(Employee.employment_status)
    )).all()
    active_employees = await db.scalar(
        select(func.count()).select_from(Employee).where(
            Employee.id.in_(employee_scope), Employee.status == "active",
            Employee.employment_status == "active",
        )
    )

    valid_records = (
        AttendanceRecord.employee_id.in_(employee_scope),
        AttendanceRecord.office_id.in_(site_ids),
        AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
        AttendanceRecord.actual_check_in.is_not(None),
    )
    rank = case(
        (AttendanceRecord.approval_status == "pending", 3),
        (AttendanceRecord.attendance_status == "present", 1),
        (AttendanceRecord.attendance_status == "late", 2),
        else_=3,
    )
    daily_status = select(
        AttendanceRecord.attendance_date.label("day"), func.min(rank).label("rank"),
    ).where(
        *valid_records, AttendanceRecord.attendance_date.between(start, snapshot),
    ).group_by(AttendanceRecord.attendance_date, AttendanceRecord.employee_id).subquery()
    rows = (await db.execute(
        select(daily_status.c.day, daily_status.c.rank, func.count())
        .group_by(daily_status.c.day, daily_status.c.rank)
    )).all()
    daily = {
        start + timedelta(days=index): dict.fromkeys(STATUS_KEYS.values(), 0)
        for index in range(days)
    }
    for day, status_rank, count in rows:
        daily[day][STATUS_KEYS[status_rank]] = count

    site_status = select(
        AttendanceRecord.office_id.label("office"), func.min(rank).label("rank"),
    ).where(
        *valid_records, AttendanceRecord.attendance_date == snapshot,
    ).group_by(AttendanceRecord.office_id, AttendanceRecord.employee_id).subquery()
    site_rows = (await db.execute(
        select(site_status.c.office, site_status.c.rank, func.count())
        .group_by(site_status.c.office, site_status.c.rank)
    )).all()
    grouped = {key: dict.fromkeys(STATUS_KEYS.values(), 0) for key in site_ids}
    for site, status_rank, count in site_rows:
        grouped[site][STATUS_KEYS[status_rank]] = count

    coverage, site_coverage, roster_rows = await roster_coverage(
        db, workforce_scope, site_ids, previous_start, snapshot, generated_at, service_line,
    )

    def comparison(rows):
        current, previous = counts(), counts()
        for day, values in rows:
            target = current if day >= start else previous
            for key, value in values.items():
                target[key] += value
        return {"current": current, "previous": previous}

    leave_conditions = []
    if not ctx.is_auditor:
        if ctx.can_manage_organization(ctx.organization_id):
            leave_conditions.append(and_(
                LeaveRequest.supervisor_reviewed_at.is_not(None),
                LeaveRequest.supervisor_reviewed_by.is_distinct_from(ctx.user.id),
            ))
        if ctx.employee_id and ctx.roles & DIRECT_REPORT_REVIEW_ROLES:
            leave_conditions.append(and_(
                LeaveRequest.supervisor_reviewed_at.is_(None), Employee.manager_id == ctx.employee_id,
            ))
    leave_pending = None
    leave_queue = []
    if leave_conditions:
        stage = case((LeaveRequest.supervisor_reviewed_at.is_(None), "supervisor"), else_="hr")
        queued_at = func.coalesce(LeaveRequest.supervisor_reviewed_at, LeaveRequest.created_at)
        queue = (await db.execute(
            select(LeaveRequest.id, Employee.full_name, LeaveRequest.leave_type,
                   LeaveRequest.start_date, LeaveRequest.end_date,
                   stage.label("stage"), queued_at.label("queued_at"),
                   func.count().over().label("total"))
            .join(Employee, Employee.id == LeaveRequest.employee_id)
            .where(
                LeaveRequest.organization_id == ctx.organization_id,
                LeaveRequest.employee_id.in_(employee_scope),
                LeaveRequest.employee_id.is_distinct_from(ctx.employee_id),
                LeaveRequest.status == "pending", or_(*leave_conditions),
            ).order_by(queued_at, LeaveRequest.id).limit(6)
        )).all()
        leave_pending = queue[0].total if queue else 0
        leave_queue = [{"id": item.id, "employee_name": item.full_name, "leave_type": item.leave_type,
                        "stage": item.stage, "queued_at": item.queued_at,
                        "start_date": item.start_date, "end_date": item.end_date} for item in queue]

    events_stmt = (
        select(
            AttendanceEvent.id, AttendanceEvent.event_type, AttendanceEvent.event_timestamp,
            Employee.full_name, Office.name.label("office_name"), AttendanceRecord.attendance_status,
            AttendanceEvent.rejection_reason, AttendanceRecord.approval_status,
        )
        .join(AttendanceRecord, AttendanceRecord.id == AttendanceEvent.attendance_record_id)
        .join(Employee, Employee.id == AttendanceRecord.employee_id)
        .join(Office, Office.id == AttendanceRecord.office_id)
        .where(
            AttendanceEvent.organization_id == AttendanceRecord.organization_id,
            AttendanceEvent.employee_id == AttendanceRecord.employee_id,
            AttendanceRecord.employee_id.in_(employee_scope),
            AttendanceRecord.office_id.in_(site_ids),
            AttendanceEvent.event_timestamp >= datetime.combine(start, time.min, JAKARTA),
            AttendanceEvent.event_timestamp <= generated_at,
        )
    )
    activity_pages = 0
    limit = 5
    if activity_page is not None:
        limit = 20
        total_events = await db.scalar(select(func.count()).select_from(events_stmt.subquery()))
        activity_pages = ceil((total_events or 0) / limit)
        events_stmt = events_stmt.offset((activity_page - 1) * limit)
    events = (await db.execute(events_stmt.order_by(
        AttendanceEvent.event_timestamp.desc(), AttendanceEvent.id.desc(),
    ).limit(limit))).all()
    return {
        "generated_at": generated_at,
        "snapshot_date": snapshot,
        "period_start": start,
        "previous_start": previous_start,
        "active_employees": active_employees or 0,
        "leave_pending": leave_pending,
        "leave_queue": leave_queue,
        "organizations": organization_options,
        "roster": coverage.get(snapshot, counts()),
        "roster_rows": roster_rows,
        "comparison": comparison(coverage.items()),
        "sites": all_sites,
        "employment": [{"status": key, "count": count} for key, count in employment],
        "attendance": [{"date": day, **counts, "scheduled": coverage[day]["scheduled"]} for day, counts in daily.items()],
        "site_attendance": [{**site, **grouped[site["id"]],
                             "scheduled_today": site_coverage[(site["id"], snapshot)]["scheduled"],
                             "comparison": comparison(
                                 (day, site_coverage[(site["id"], day)])
                                 for day in (previous_start + timedelta(days=i) for i in range(2 * days))
                             )} for site in all_sites if site["id"] in grouped],
        "recent_activity": [{
            "id": str(row.id), "event_type": row.event_type, "employee_name": row.full_name,
            "office_name": row.office_name,
            "status": ("rejected" if row.rejection_reason else
                       "pending_review" if row.approval_status == "pending" and row.attendance_status in ("present", "late")
                       else row.attendance_status),
            "occurred_at": row.event_timestamp.isoformat(),
        } for row in events],
        "activity_pages": activity_pages,
    }
