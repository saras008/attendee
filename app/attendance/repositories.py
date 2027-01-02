from datetime import date, timedelta
from functools import cache
from uuid import UUID

from sqlalchemy import String, and_, bindparam, cast, case, func, or_, select, true
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.entities import (
    AttendanceApproval,
    AttendanceEvent,
    AttendanceException,
    AttendanceRecord,
    AttendanceSession,
    BkoAssignment,
    DriverTransfer,
    Employee,
    EmployeeOffice,
    Office,
    Organization,
    RosterAssignment,
    Shift,
)
from app.permissions.context import HR_ADMIN, AUDITOR, SUPER_ADMIN, SUPERVISOR, TenantContext
from app.repositories.base import paginate
from app.repositories.tenant import employee_office_ids


async def primary_office_id(db: AsyncSession, employee_id: UUID) -> UUID:
    row = (
        await db.execute(
            select(EmployeeOffice.office_id)
            .where(EmployeeOffice.employee_id == employee_id)
            .order_by(EmployeeOffice.is_primary.desc(), EmployeeOffice.created_at.asc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if row is None:
        raise ConflictError("Employee has no assigned office")
    return row


async def require_accessible_office(
    db: AsyncSession, ctx: TenantContext, employee_id: UUID, office_id: UUID | None, *, duty_id=None
) -> UUID:
    office_ids = await employee_office_ids(db, employee_id)
    selected = office_id or await primary_office_id(db, employee_id)
    if selected not in office_ids:
        # A temporary assignment grants access only for this attendance operation.
        if not duty_id or not await db.scalar(select(RosterAssignment.id).join(
            BkoAssignment, BkoAssignment.id == RosterAssignment.bko_assignment_id
        ).where(
            BkoAssignment.organization_id == ctx.organization_id,
            BkoAssignment.office_id == selected,
            BkoAssignment.post_id == RosterAssignment.post_id,
            BkoAssignment.replacement_employee_id == employee_id,
            BkoAssignment.status == "active",
            RosterAssignment.id == duty_id,
            RosterAssignment.organization_id == ctx.organization_id,
            RosterAssignment.employee_id == employee_id,
            RosterAssignment.office_id == selected,
            RosterAssignment.source == "bko",
            RosterAssignment.status.in_(("assigned", "checked_in")),
        )):
            raise ForbiddenError("Office is not assigned to this employee")
    office = await db.get(Office, selected)
    if office is None or office.deleted_at or office.organization_id != ctx.organization_id:
        raise ForbiddenError("Office is not accessible")
    if office.status != "active":
        raise ConflictError("Office is inactive")
    return selected


async def resolve_check_in_assignment(
    db, ctx, employee_id, workday, now, requested_office=None, *, for_update=False
):
    if for_update:
        await db.execute(select(Employee.id).where(
            Employee.id == employee_id, Employee.organization_id == ctx.organization_id
        ).with_for_update())
    shifts = (await db.execute(select(
        RosterAssignment.office_id, RosterAssignment.planned_start, RosterAssignment.planned_end,
    ).where(
        RosterAssignment.organization_id == ctx.organization_id,
        RosterAssignment.employee_id == employee_id,
        or_(RosterAssignment.duty_date == workday,
            (RosterAssignment.planned_start <= now + timedelta(hours=2)) & (RosterAssignment.planned_end > now)),
        RosterAssignment.status.in_(("assigned", "checked_in")),
    ))).all()
    office_ids = {site for site, start, end in shifts if start <= now < end}
    if not office_ids:
        office_ids = {site for site, _, _ in shifts}
    if len(office_ids) == 1:
        assigned = next(iter(office_ids))
        if requested_office is not None and requested_office != assigned:
            raise ConflictError("Gunakan lokasi penugasan shift yang berlaku.")
        requested_office = assigned
    if office_ids and requested_office is None:
        requested_office = await primary_office_id(db, employee_id)
    if office_ids and requested_office not in office_ids:
        raise ConflictError("Gunakan lokasi penugasan shift yang berlaku.")
    selected = requested_office or await primary_office_id(db, employee_id)
    if not requested_office and not shifts and await db.scalar(select(Employee.id).where(
            Employee.id == employee_id, Employee.organization_id == ctx.organization_id,
            Employee.service_line == "driver")):
        from app.driver.placements import resolve
        placement, allowed = await resolve(db, ctx.organization_id, employee_id, workday)
        if placement and selected not in {c.office_id for c, _ in allowed.values()}:
            selected = min((c.office_id for c, _ in allowed.values()), key=str)
    duty = await resolve_duty(db, ctx.organization_id, employee_id, selected, now, for_update=for_update)
    await require_accessible_office(db, ctx, employee_id, selected, duty_id=duty.id if duty else None)
    return selected, duty


async def get_attendance_session(
    db: AsyncSession, organization_id: UUID, session_id: UUID
) -> AttendanceSession:
    session = await db.scalar(
        select(AttendanceSession).where(
            AttendanceSession.id == session_id,
            AttendanceSession.organization_id == organization_id,
        )
    )
    if session is None:
        raise NotFoundError("Attendance session not found")
    return session


async def get_event_by_idempotency(
    db: AsyncSession, organization_id: UUID, employee_id: UUID, key: str
) -> AttendanceEvent | None:
    return await db.scalar(
        select(AttendanceEvent).where(
            AttendanceEvent.organization_id == organization_id,
            AttendanceEvent.employee_id == employee_id,
            AttendanceEvent.idempotency_key == key,
        )
    )


async def get_submission_event(
    db: AsyncSession, organization_id: UUID, employee_id: UUID,
    client_event_id: str | None, idempotency_key: str, *, client_first: bool,
) -> AttendanceEvent | None:
    """Keep the historical precedence of each caller with one scoped query."""
    if not client_event_id:
        return await get_event_by_idempotency(db, organization_id, employee_id, idempotency_key)
    same_client = AttendanceEvent.client_event_id == client_event_id
    same_key = AttendanceEvent.idempotency_key == idempotency_key
    preferred = same_client if client_first else same_key
    return await db.scalar(
        select(AttendanceEvent)
        .where(
            AttendanceEvent.organization_id == organization_id,
            AttendanceEvent.employee_id == employee_id,
            same_client | same_key,
        )
        .order_by(preferred.desc().nulls_last())
        .limit(1)
    )


async def resolve_duty(db, org_id, employee_id, office_id, attempted_at, *, for_update=False):
    stmt = select(RosterAssignment).where(
        RosterAssignment.organization_id == org_id,
        RosterAssignment.employee_id == employee_id,
        RosterAssignment.office_id == office_id,
        RosterAssignment.status.in_(("assigned", "checked_in", "checked_out", "completed")),
        RosterAssignment.planned_start <= attempted_at + timedelta(hours=2),
        RosterAssignment.planned_end > attempted_at,
    ).order_by(RosterAssignment.planned_start)
    candidates = list(await db.scalars(stmt.with_for_update() if for_update else stmt))
    active = [r for r in candidates if r.planned_start <= attempted_at]
    matches = active or candidates
    if len(matches) > 1:
        raise ConflictError("Penugasan ambigu. Minta pengawas memeriksa jadwal.")
    return matches[0] if matches else None


async def get_record_for_workday(
    db: AsyncSession, organization_id: UUID, employee_id: UUID, workday: date, assignment_id: UUID | None = None
) -> AttendanceRecord | None:
    return await db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.organization_id == organization_id,
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.attendance_date == workday,
            or_(AttendanceRecord.roster_assignment_id.is_(None),
                AttendanceRecord.roster_assignment_id == assignment_id) if assignment_id else True,
            AttendanceRecord.attendance_status != "rejected",
        )
    )


async def get_open_record(
    db: AsyncSession,
    organization_id: UUID,
    employee_id: UUID,
    *,
    on_date: date | None = None,
    max_lookback_days: int = 7,
    for_update: bool = False,
) -> AttendanceRecord | None:
    stmt = (
        select(AttendanceRecord)
        .where(
            AttendanceRecord.organization_id == organization_id,
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.actual_check_in.is_not(None),
            AttendanceRecord.attendance_status != "rejected",
        )
        .order_by(AttendanceRecord.actual_check_in.desc(), AttendanceRecord.received_at.desc())
        .limit(1)
    )
    if on_date is not None:
        stmt = stmt.where(
            AttendanceRecord.attendance_date >= on_date - timedelta(days=max_lookback_days),
            # A night duty can start tomorrow in site time or admit an early check-in.
            AttendanceRecord.attendance_date <= on_date + timedelta(days=1),
        )
    if for_update:
        stmt = stmt.with_for_update()
    # A completed newer shift must not expose an older missing checkout again.
    latest = await db.scalar(stmt)
    return latest if latest and latest.actual_check_out is None else None


async def get_record(
    db: AsyncSession, ctx: TenantContext, record_id: UUID, *, for_update: bool = False
) -> AttendanceRecord:
    stmt = select(AttendanceRecord).options(selectinload(AttendanceRecord.employee)).where(
        AttendanceRecord.id == record_id,
        AttendanceRecord.organization_id == ctx.organization_id,
    )
    if for_update:
        # A concurrent reviewer may have committed while this session held a cached pending row.
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    record = await db.scalar(stmt)
    if record is None:
        raise NotFoundError("Attendance record not found")
    if (AUDITOR in ctx.roles and record.employee_id != ctx.employee_id
            and not ctx.can_read_report_office(record.organization_id, record.office_id)):
        raise ForbiddenError("Attendance site is outside your scope")
    if record.employee_id != ctx.employee_id and not can_read_all(ctx):
        if not ctx.can_access_office(record.organization_id, record.office_id):
            raise ForbiddenError("Attendance site is outside your scope")
        from app.phase6.services import scoped_employee_ids

        scope = scoped_employee_ids(ctx)
        allowed = False
        if scope is not None:
            allowed = bool(
                await db.scalar(select(Employee.id).where(Employee.id == record.employee_id, Employee.id.in_(scope)))
            )
        if not allowed:
            office_ids = await employee_office_ids(db, record.employee_id)
            employee = await db.get(Employee, record.employee_id)
            manager_id = employee.manager_id if employee else None
            if not ctx.can_access_employee(
                record.organization_id, record.employee_id, manager_id, office_ids
            ):
                raise ForbiddenError("Attendance record is outside your scope")
    return record


def can_read_all(ctx: TenantContext) -> bool:
    return bool({SUPER_ADMIN, HR_ADMIN, AUDITOR} & ctx.roles)


async def add_exception(
    db: AsyncSession,
    *,
    organization_id: UUID,
    employee_id: UUID,
    code: str,
    severity: str = "warning",
    record_id: UUID | None = None,
    event_id: UUID | None = None,
    details: dict | None = None,
) -> AttendanceException:
    item = AttendanceException(
        organization_id=organization_id,
        employee_id=employee_id,
        attendance_record_id=record_id,
        attendance_event_id=event_id,
        code=code,
        severity=severity,
        status="open",
        details=details or {},
    )
    db.add(item)
    await db.flush()
    return item


def record_service_filter(service_line):
    """Prefer the immutable entry, including for employees transferred since then."""
    if not service_line:
        return True
    transferred_later = select(DriverTransfer.employee_id).where(
        DriverTransfer.employee_id == AttendanceRecord.employee_id,
        DriverTransfer.organization_id == AttendanceRecord.organization_id,
        DriverTransfer.applied_at > AttendanceRecord.occurred_at,
    ).exists()
    current = select(Employee.service_line).where(
        Employee.id == AttendanceRecord.employee_id,
        Employee.organization_id == AttendanceRecord.organization_id,
    ).correlate(AttendanceRecord).scalar_subquery()
    return func.coalesce(AttendanceRecord.service_line_at_entry,
                         case((transferred_later, "manpower"), else_=current)) == service_line


async def list_records(
    db: AsyncSession,
    ctx: TenantContext,
    *,
    page: int,
    page_size: int,
    employee_id: UUID | None = None,
    office_id: UUID | None = None,
    organization_id: UUID | None = None,
    all_organizations: bool = False,
    service_line: str | None = None,
    attendance_status: str | None = None,
    approval_status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    missing_checkout: bool = False,
    own_only: bool = False,
    exception_code: str | None = None,
    duration_exception: str | None = None,
    primary_only: bool = False,
    page_by_employee: bool = False,
    sort_by: str = "attendance_date",
    sort_order: str = "desc",
    rejected_activity: bool = False,
    search: str | None = None,
    shift_search: str | None = None,
) -> tuple[list[AttendanceRecord], int]:
    local_auditor = AUDITOR in ctx.roles and not ctx.organization_wide_reports
    if local_auditor and office_id and not own_only and office_id not in ctx.report_office_ids:
        raise ForbiddenError("Attendance site is outside your scope")
    office = await db.get(Office, office_id) if office_id and not own_only else None
    target_org = (organization_id or (office.organization_id if office else None)
                  or ctx.organization_id)
    ctx.assert_org_access(target_org)
    if office_id and not own_only:
        if not office or office.deleted_at or office.organization_id != target_org or not ctx.can_access_office(target_org, office_id):
            raise ForbiddenError("Office is outside your scope")
    employee_loader = (
        joinedload(AttendanceRecord.employee).load_only(Employee.full_name, Employee.employee_number)
        if own_only else selectinload(AttendanceRecord.employee)
    )
    stmt = select(AttendanceRecord).options(employee_loader)
    if all_organizations and not (own_only or office_id or organization_id or employee_id):
        if not ctx.is_super_admin:
            stmt = stmt.where(AttendanceRecord.organization_id.in_(ctx.organization_ids))
        if not can_read_all(ctx):
            stmt = stmt.where(AttendanceRecord.office_id.in_(ctx.office_ids or ctx.employee_office_ids))
    else:
        stmt = stmt.where(AttendanceRecord.organization_id == target_org)
    if own_only:
        if ctx.employee_id is None:
            raise ForbiddenError("Employee account required")
        stmt = stmt.where(AttendanceRecord.employee_id == ctx.employee_id)
    elif employee_id:
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
        if not can_read_all(ctx):
            if ctx.employee_id != employee_id:
                target = await db.get(Employee, employee_id)
                if target is None or target.organization_id != ctx.organization_id:
                    raise ForbiddenError("Attendance records are outside your scope")
                office_ids = await employee_office_ids(db, employee_id)
                if not ctx.can_access_employee(
                    target.organization_id, target.id, target.manager_id, office_ids
                ):
                    raise ForbiddenError("Attendance records are outside your scope")
    elif not can_read_all(ctx):
        from app.phase6.services import scoped_employee_ids

        scope = scoped_employee_ids(ctx)
        if scope is None:
            pass
        else:
            stmt = stmt.where(AttendanceRecord.employee_id.in_(scope))
    if local_auditor and not own_only:
        stmt = stmt.where(or_(
            AttendanceRecord.employee_id == ctx.employee_id,
            AttendanceRecord.office_id.in_(ctx.report_office_ids),
        ))
    if not own_only and not can_read_all(ctx):
        offices = ctx.office_ids or ctx.employee_office_ids
        stmt = stmt.where(or_(AttendanceRecord.employee_id == ctx.employee_id,
                              AttendanceRecord.office_id.in_(offices)))
        if SUPERVISOR in ctx.roles:
            stmt = stmt.where(or_(
                AttendanceRecord.employee_id == ctx.employee_id,
                AttendanceRecord.employee_id.in_(select(Employee.id).where(Employee.manager_id == ctx.employee_id)),
            ))
    if office_id:
        stmt = stmt.where(AttendanceRecord.office_id == office_id)
    if search or sort_by == "employee_name":
        stmt = stmt.join(Employee, Employee.id == AttendanceRecord.employee_id)
    if service_line:
        stmt = stmt.where(record_service_filter(service_line))
    if rejected_activity:
        # Failed events can belong to an otherwise accepted attendance record.
        from sqlalchemy import Date, cast
        events = select(AttendanceEvent.id).select_from(AttendanceEvent).join(Office, Office.id == AttendanceRecord.office_id).where(
            AttendanceEvent.attendance_record_id == AttendanceRecord.id,
            AttendanceEvent.organization_id == AttendanceRecord.organization_id,
            AttendanceEvent.employee_id == AttendanceRecord.employee_id,
            AttendanceEvent.rejection_reason.is_not(None),
            AttendanceEvent.event_timestamp <= func.now(),
        ).correlate(AttendanceRecord)
        local_day = cast(func.timezone(Office.timezone, AttendanceEvent.event_timestamp), Date)
        if date_from:
            events = events.where(local_day >= date_from)
        if date_to:
            events = events.where(local_day <= date_to)
        stmt = stmt.where(events.exists())
    elif not missing_checkout:
        if date_from:
            stmt = stmt.where(AttendanceRecord.attendance_date >= date_from)
        if date_to:
            stmt = stmt.where(AttendanceRecord.attendance_date <= date_to)
    if exception_code:
        stmt = stmt.where(select(AttendanceException.id).where(
            AttendanceException.attendance_record_id == AttendanceRecord.id,
            AttendanceException.organization_id == AttendanceRecord.organization_id,
            AttendanceException.code == exception_code,
        ).exists())
    if primary_only:
        rank = func.row_number().over(
            partition_by=(
                AttendanceRecord.employee_id, AttendanceRecord.attendance_date, AttendanceRecord.roster_assignment_id,
                case((AttendanceRecord.attendance_date.is_(None), AttendanceRecord.id)),
            ),
            order_by=(
                case((AttendanceRecord.attendance_status.in_(["rejected", "cancelled"]), 1), else_=0),
                AttendanceRecord.received_at.desc().nulls_last(), AttendanceRecord.id.desc(),
            ),
        ).label("rank")
        ranked = stmt.with_only_columns(AttendanceRecord.id, rank).subquery()
        stmt = stmt.where(AttendanceRecord.id.in_(select(ranked.c.id).where(ranked.c.rank == 1)))
    if search:
        stmt = stmt.join(Office, Office.id == AttendanceRecord.office_id).where(or_(
            Employee.full_name.icontains(search, autoescape=True),
            Employee.employee_number.icontains(search, autoescape=True),
            Office.name.icontains(search, autoescape=True),
        ))
    if shift_search:
        stmt = stmt.join(Shift, Shift.id == AttendanceRecord.shift_id).where(or_(
            Shift.name.icontains(shift_search, autoescape=True),
            Shift.code.icontains(shift_search, autoescape=True),
        ))
    if attendance_status == "confirmed":
        stmt = stmt.where(
            AttendanceRecord.attendance_status.in_(("present", "late")),
            AttendanceRecord.approval_status.is_distinct_from("pending"),
            AttendanceRecord.actual_check_in.is_not(None),
        )
    elif attendance_status == "pending_review":
        stmt = stmt.where(
            AttendanceRecord.attendance_status.in_(("present", "late", "pending_review")),
            or_(AttendanceRecord.attendance_status == "pending_review", AttendanceRecord.approval_status == "pending"),
        )
    elif attendance_status == "late":
        stmt = stmt.where(AttendanceRecord.attendance_status == "late",
                          AttendanceRecord.approval_status.is_distinct_from("pending"),
                          AttendanceRecord.actual_check_in.is_not(None))
    elif attendance_status:
        stmt = stmt.where(AttendanceRecord.attendance_status == attendance_status)
    if approval_status:
        stmt = stmt.where(AttendanceRecord.approval_status == approval_status)
    if duration_exception:
        stmt = stmt.where(
            AttendanceRecord.actual_check_in.is_not(None),
            AttendanceRecord.actual_check_out.is_not(None),
            AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
        )
        if duration_exception == "early_departure":
            stmt = stmt.where(AttendanceRecord.early_departure_minutes > 0)
        elif duration_exception == "work_shortfall":
            stmt = stmt.where(AttendanceRecord.target_work_minutes > AttendanceRecord.actual_work_minutes)
    if missing_checkout:
        stmt = stmt.where(
            AttendanceRecord.actual_check_in.is_not(None),
            AttendanceRecord.actual_check_out.is_(None),
            AttendanceRecord.attendance_status.notin_(["rejected", "cancelled"]),
        )
    if page_by_employee:
        # Page the authorized people, never split duties of the same person across pages.
        people = stmt.with_only_columns(AttendanceRecord.employee_id).distinct().order_by(
            AttendanceRecord.employee_id
        )
        ids, total = await paginate(db, people, page, page_size)
        if not ids:
            return [], total
        rows = await db.scalars(stmt.where(AttendanceRecord.employee_id.in_(ids)).order_by(
            AttendanceRecord.employee_id, AttendanceRecord.attendance_date,
            AttendanceRecord.occurred_at, AttendanceRecord.id,
        ))
        return list(rows), total
    column = {
        "attendance_date": AttendanceRecord.attendance_date,
        "employee_name": Employee.full_name,
        "actual_check_in": AttendanceRecord.actual_check_in,
        "actual_check_out": AttendanceRecord.actual_check_out,
        "actual_work_minutes": AttendanceRecord.actual_work_minutes,
    }[sort_by]
    order = column.asc() if sort_order == "asc" else column.desc()
    stmt = stmt.order_by(order.nulls_last(), AttendanceRecord.received_at.desc(), AttendanceRecord.id.desc())
    if own_only:
        # Personal history has one employee. Load only the two names used by the
        # response and keep the count independent of the page, including empty pages.
        total = stmt.with_only_columns(func.count(), maintain_column_froms=True).order_by(None).correlate(None)
        rows = (await db.execute(
            stmt.add_columns(total.scalar_subquery()).limit(page_size).offset((page - 1) * page_size)
        )).all()
        if rows:
            return [record for record, _ in rows], rows[0][1]
        return [], int(await db.scalar(total)) if page > 1 else 0
    return await paginate(db, stmt, page, page_size)


def review_match(row=AttendanceRecord):
    """Direct exceptions and open device signals for the same employee, office and duty."""
    case = AttendanceException
    duty = func.coalesce(cast(row.roster_assignment_id, String), cast(row.attendance_date, String))
    observed = and_(
        case.attendance_record_id.is_(None),
        case.code == "mock_location_signal",
        case.status == "open",
        case.details["office_id"].as_string() == cast(row.office_id, String),
        case.details["duty"].as_string() == duty,
    )
    return and_(
        case.organization_id == row.organization_id,
        case.employee_id == row.employee_id,
        or_(case.attendance_record_id == row.id, observed),
    )


def _record_detail_query(source):
    """Reuse the SQL structure only. Authorized IDs are bound on each execution."""
    record = source if source is AttendanceRecord else source.c
    columns = (
        (record.id, record.organization_id, record.employee_id, record.office_id, record.shift_id)
        if source is AttendanceRecord else tuple(source.c)
    )
    codes = (
        select(func.array_agg(AttendanceException.code))
        .where(review_match(record))
        .correlate(source)
        .scalar_subquery()
        .label("review_codes")
    )
    event, approval = AttendanceEvent, AttendanceApproval
    # Independent index lookups avoid multiplying attempts by approval history.
    attempt = (
        select(
            event.event_type, event.event_timestamp, event.geofence_result,
            event.gps_accuracy_meters, event.metadata_json.label("metadata_json"),
        )
        .where(
            event.attendance_record_id == record.id,
            event.organization_id == record.organization_id,
            event.employee_id == record.employee_id,
            event.geofence_status.in_(("outside", "poor_accuracy", "manual_review")),
        )
        .order_by(event.event_timestamp.desc(), event.created_at.desc(), event.id.desc())
        .limit(1)
        .correlate(source)
        .lateral()
    )
    decision = (
        select(approval.decision, approval.comments, approval.created_at)
        .where(
            approval.attendance_record_id == record.id,
            approval.organization_id == record.organization_id,
        )
        .order_by(approval.created_at.desc(), approval.id.desc())
        .limit(1)
        .correlate(source)
        .lateral()
    )
    query = (
        select(
            *columns, Office.name.label("office_name"), Office.timezone,
            Organization.name.label("organization_name"), Shift.name.label("shift_name"),
            attempt, decision, codes,
        )
        .select_from(source)
        .outerjoin(Office, and_(Office.id == record.office_id, Office.organization_id == record.organization_id))
        .outerjoin(Organization, Organization.id == Office.organization_id)
        .outerjoin(Shift, and_(Shift.id == record.shift_id, Shift.organization_id == record.organization_id))
        .outerjoin(attempt, true())
        .outerjoin(decision, true())
    )
    return query


@cache
def _detail_by_ids():
    return _record_detail_query(AttendanceRecord).where(
        AttendanceRecord.id.in_(bindparam("record_ids", expanding=True))
    )


@cache
def _personal_history_query(has_start: bool, has_end: bool):
    """Page the narrow employee projection once before attaching evidence."""
    record = AttendanceRecord
    scope = [
        record.organization_id == bindparam("history_org"),
        record.employee_id == bindparam("history_employee"),
    ]
    if has_start:
        scope.append(record.attendance_date >= bindparam("history_start"))
    if has_end:
        scope.append(record.attendance_date <= bindparam("history_end"))
    # Only columns used for display, deadlines and review_version. In particular,
    # raw coordinates, idempotency keys and driver payloads never leave PostgreSQL.
    fields = (
        record.id, record.organization_id, record.employee_id, record.office_id, record.shift_id,
        record.roster_assignment_id, record.assignment_review_required, record.service_line_at_entry,
        record.attendance_type, record.status, record.occurred_at, record.received_at,
        record.attendance_date, record.scheduled_check_in, record.scheduled_check_out,
        record.actual_check_in, record.actual_check_out, record.check_in_status,
        record.check_out_status, record.attendance_status, record.late_minutes,
        record.early_departure_minutes, record.actual_work_minutes, record.target_work_minutes,
        record.applied_break_minutes, record.applied_grace_minutes, record.overtime_minutes,
        record.approval_status, record.policy_snapshot, record.verification_metadata,
    )
    page = (
        select(*fields, func.count().over().label("history_total"))
        .where(*scope)
        .order_by(record.attendance_date.desc().nulls_last(), record.received_at.desc(), record.id.desc())
        .limit(bindparam("history_limit")).offset(bindparam("history_offset")).subquery()
    )
    count = select(func.count()).select_from(record).where(*scope)
    row = page.c
    query = (
        _record_detail_query(page)
        .outerjoin(Employee, and_(Employee.id == row.employee_id, Employee.organization_id == row.organization_id))
        .add_columns(
            Employee.full_name.label("employee_name"), Employee.employee_number,
        )
        .order_by(row.attendance_date.desc().nulls_last(), row.received_at.desc(), row.id.desc())
    )
    return query, count


async def personal_history(
    db: AsyncSession, ctx: TenantContext, *, page: int, page_size: int,
    date_from: date | None = None, date_to: date | None = None,
):
    ctx.assert_org_access(ctx.organization_id)
    if ctx.employee_id is None:
        raise ForbiddenError("Employee account required")
    query, count = _personal_history_query(date_from is not None, date_to is not None)
    params = dict(
        history_org=ctx.organization_id, history_employee=ctx.employee_id,
        history_start=date_from, history_end=date_to,
        history_limit=page_size, history_offset=(page - 1) * page_size,
    )
    rows = (await db.execute(query, params)).all()
    if not rows:
        return [], (int(await db.scalar(count, params)) if page > 1 else 0), {}
    return rows, rows[0].history_total, {row.id: row for row in rows}


async def record_details(db: AsyncSession, records: list[AttendanceRecord]):
    """One row per authorized record, even without a geofence event or decision."""
    if not records:
        return {}
    # Do not attach newly reassigned details to an earlier authorized snapshot.
    scope = {r.id: (r.organization_id, r.employee_id, r.office_id, r.shift_id) for r in records}
    rows = await db.execute(_detail_by_ids(), {"record_ids": list(scope)})
    return {
        row.id: row for row in rows
        if (row.organization_id, row.employee_id, row.office_id, row.shift_id) == scope[row.id]
    }


async def record_summary(
    db: AsyncSession, ctx: TenantContext, *, employee_id: UUID | None = None
) -> dict[str, int]:
    stmt = select(
        func.count().label("total"),
        func.coalesce(func.sum(
            case((AttendanceRecord.attendance_status == "present", 1), else_=0)
        ), 0).label("present"),
        func.coalesce(func.sum(
            case((AttendanceRecord.attendance_status == "late", 1), else_=0)
        ), 0).label("late"),
        func.coalesce(func.sum(
            case((AttendanceRecord.attendance_status == "pending_review", 1), else_=0)
        ), 0).label("pending_review"),
        func.coalesce(func.sum(
            case((AttendanceRecord.attendance_status == "rejected", 1), else_=0)
        ), 0).label("rejected"),
        func.coalesce(func.sum(
            case((AttendanceRecord.approval_status == "approved", 1), else_=0)
        ), 0).label("approved"),
        func.coalesce(func.sum(AttendanceRecord.actual_work_minutes), 0).label("work_minutes"),
        func.coalesce(func.sum(AttendanceRecord.overtime_minutes), 0).label("overtime"),
    ).where(AttendanceRecord.organization_id == ctx.organization_id)
    if employee_id:
        if not can_read_all(ctx) and ctx.employee_id != employee_id:
            target = await db.get(Employee, employee_id)
            if target is None or target.organization_id != ctx.organization_id:
                raise ForbiddenError("Attendance summary is outside your scope")
            office_ids = await employee_office_ids(db, employee_id)
            if not ctx.can_access_employee(
                target.organization_id, target.id, target.manager_id, office_ids
            ):
                raise ForbiddenError("Attendance summary is outside your scope")
        stmt = stmt.where(AttendanceRecord.employee_id == employee_id)
    elif not can_read_all(ctx):
        from app.phase6.services import scoped_employee_ids

        scope = scoped_employee_ids(ctx)
        if scope is None:
            pass
        else:
            stmt = stmt.where(AttendanceRecord.employee_id.in_(scope))
    row = (await db.execute(stmt)).one()
    total = int(row.total or 0)
    return {
        "total": total,
        "present": int(row.present or 0),
        "late": int(row.late or 0),
        "pending_review": int(row.pending_review or 0),
        "rejected": int(row.rejected or 0),
        "approved": int(row.approved or 0),
        "average_work_minutes": int((row.work_minutes or 0) // total) if total else 0,
        "total_overtime_minutes": int(row.overtime or 0),
    }
