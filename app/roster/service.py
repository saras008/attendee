from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Request
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    BkoAssignment, CheckoutOverride, Employee, Office, RosterAssignment, RosterHandover, RosterPost,
    PatrolRouteAssignment, PatrolScan, VisitorLog,
)
from app.permissions.context import (
    BUJP_ADMIN, HR_ADMIN, KORLAP, OFFICE_ADMIN, SQUAD_LEADER, SUPER_ADMIN, SUPERVISOR, TenantContext,
)
from app.driver.policy import require_enabled
from app.services.audit_service import log_audit

MANAGE_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}
OVERRIDE_ROLES = {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _can_manage(ctx: TenantContext) -> bool:
    return bool(ctx.roles & MANAGE_ROLES)


def _assert_office_scope(ctx: TenantContext, organization_id: UUID, office_id: UUID) -> None:
    if not ctx.can_access_office(organization_id, office_id):
        raise ForbiddenError("Office scope required")
    if not ctx.is_super_admin and not (ctx.roles & {HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP, SUPERVISOR}):
        # supervisor can read; manage checked separately
        pass


async def _get_office(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await db.get(Office, office_id)
    if office is None:
        raise NotFoundError("Office not found")
    ctx.assert_org_access(office.organization_id)
    if not ctx.can_access_office(office.organization_id, office_id):
        raise ForbiddenError("Office scope required")
    return office


async def create_post(db: AsyncSession, ctx: TenantContext, payload, request: Request | None = None) -> RosterPost:
    if not _can_manage(ctx):
        raise ForbiddenError("Roster management permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    if not ctx.can_manage_office(office.organization_id, office.id) and not (ctx.roles & {BUJP_ADMIN, SQUAD_LEADER, KORLAP}):
        raise ForbiddenError("Office management permission required")
    if payload.service_line == "driver":
        await require_enabled(db, office.organization_id)
    existing = await db.scalar(select(RosterPost).where(RosterPost.office_id == office.id, RosterPost.code == payload.code.upper()))
    if existing:
        raise ConflictError("Post code already exists for this office")
    post = RosterPost(
        organization_id=office.organization_id, office_id=office.id, name=payload.name,
        code=payload.code.upper(), service_line=payload.service_line,
        require_handover_for_checkout=payload.require_handover_for_checkout,
        status=payload.status, metadata_json=payload.metadata or {},
    )
    db.add(post)
    await db.flush()
    await log_audit(db, ctx, action="roster.post_created", resource_type="roster_post", resource_id=post.id,
                    organization_id=post.organization_id, after={"office_id": str(post.office_id), "code": post.code}, request=request)
    return post


async def list_posts(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None = None, status: str | None = None) -> list[RosterPost]:
    stmt = select(RosterPost)
    if ctx.is_super_admin:
        pass
    elif ctx.roles & {HR_ADMIN}:
        stmt = stmt.where(RosterPost.organization_id.in_(ctx.organization_ids))
    else:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if not allowed:
            return []
        stmt = stmt.where(RosterPost.office_id.in_(allowed))
    if office_id:
        office = await _get_office(db, ctx, office_id)
        stmt = stmt.where(RosterPost.office_id == office.id)
    if status:
        stmt = stmt.where(RosterPost.status == status)
    return list((await db.scalars(stmt.order_by(RosterPost.created_at.desc()))).all())


async def bko_shifts(db, ctx, office_id, duty_date):
    from app.core.timezones import local_zone
    from app.schedules.services.shift_matrix_service import _active_shifts, _window
    from app.schedules.services.shift_service import require_site

    if not ctx.roles & (MANAGE_ROLES | {SUPERVISOR}):
        raise ForbiddenError("BKO assignment permission required")
    office = await _get_office(db, ctx, office_id)
    await require_site(db, ctx, office.organization_id, office.id)
    rows = []
    for shift in await _active_shifts(db, office):
        start, end = _window(duty_date, shift, local_zone(office.timezone))
        rows.append(dict(id=shift.id, label=f"{shift.code} · {shift.name} · {start:%H:%M}–{end:%H:%M}",
                         planned_start=start, planned_end=end))
    return rows


async def _site_shift(db, office, shift_id, *, replacement=False):
    from app.models.entities import Shift

    shift = await db.get(Shift, shift_id, with_for_update={"read": True}) if shift_id else None
    if (not shift or shift.organization_id != office.organization_id or shift.office_id != office.id
            or (not replacement and shift.status != "active")):
        raise ValidationError("Template shift tidak tersedia di lokasi tujuan")
    return shift.id


async def create_assignment(db: AsyncSession, ctx: TenantContext, payload, request: Request | None = None) -> RosterAssignment:
    if not _can_manage(ctx):
        raise ForbiddenError("Roster management permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    if not post or post.office_id != office.id:
        raise ValidationError("Post does not belong to office")
    emp = await db.get(Employee, payload.employee_id)
    if not emp or emp.organization_id != office.organization_id:
        raise ValidationError("Employee not found in organization")
    from app.site_clients.lifecycle import duty_allowed
    await duty_allowed(db, office, post.service_line, payload.duty_date)
    if post.service_line != payload.service_line:
        await duty_allowed(db, office, payload.service_line, payload.duty_date)
    services = {post.service_line, emp.service_line, payload.service_line}
    if "driver" in services:
        org = await require_enabled(db, office.organization_id)
        from app.driver.placements import at_site
        _, contract = await at_site(db, office.organization_id, emp.id, office.id, payload.duty_date, planned=True)
        if org.driver_outsourcing:
            from app.driver.outsourcing import require_qualified
            await require_qualified(db, ctx, contract, emp.id, payload.duty_date)
        if len(services) != 1:
            raise ValidationError("Pos dan karyawan harus sesuai dengan layanan Driver")
    if not ctx.can_access_employee(emp.organization_id, emp.id, emp.manager_id):
        # managers with office scope can assign within scope
        if not (ctx.can_manage_office(office.organization_id, office.id) or (ctx.roles & {BUJP_ADMIN, SQUAD_LEADER, KORLAP})):
            raise ForbiddenError("Employee scope required")
    await db.execute(select(Employee.id).where(Employee.id == emp.id).with_for_update())
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, office.organization_id, emp.id, post.service_line, office.id, post.id, payload.duty_date, start=payload.planned_start, zone=office.timezone)
    await db.execute(select(RosterPost.id).where(RosterPost.id == post.id).with_for_update())
    overlap = await db.scalar(select(RosterAssignment.id).where(
        or_(RosterAssignment.post_id == post.id, RosterAssignment.employee_id == emp.id),
        RosterAssignment.status.in_(["assigned", "checked_in", "checked_out", "completed", "missed"]),
        RosterAssignment.planned_start < payload.planned_end,
        RosterAssignment.planned_end > payload.planned_start,
    ))
    if overlap:
        raise ConflictError("Conflicting assignment exists for post/time window")
    if payload.shift_id:
        await _site_shift(db, office, payload.shift_id)
    assignment = RosterAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id, employee_id=emp.id,
        shift_id=payload.shift_id, service_line=payload.service_line, duty_date=payload.duty_date,
        planned_start=payload.planned_start, planned_end=payload.planned_end, notes=payload.notes,
        created_by=ctx.user.id,
    )
    db.add(assignment)
    await db.flush()
    await log_audit(db, ctx, action="roster.assignment_created", resource_type="roster_assignment", resource_id=assignment.id,
                    organization_id=assignment.organization_id, after={"office_id": str(office.id), "post_id": str(post.id), "employee_id": str(emp.id)}, request=request)
    return assignment


async def list_assignments(db: AsyncSession, ctx: TenantContext, *, office_id: UUID | None = None, post_id: UUID | None = None, duty_date=None, employee_id: UUID | None = None) -> list[RosterAssignment]:
    stmt = select(RosterAssignment)
    if not ctx.is_super_admin:
        from sqlalchemy.orm import aliased

        # Pair each permission with its own office. An admin grant elsewhere
        # cannot expand a supervisor's direct team at this location.
        predicates = []
        if ctx.employee_id and not ctx.is_client_viewer:
            predicates.append(RosterAssignment.employee_id == ctx.employee_id)
        lead = aliased(Employee)
        service = select(lead.service_line).where(
            lead.id == ctx.employee_id, lead.organization_id == ctx.organization_id,
            lead.status == "active", lead.deleted_at.is_(None),
        ).scalar_subquery()
        for grant in ctx.grants:
            if grant.organization_id not in (None, ctx.organization_id):
                continue
            if grant.name == HR_ADMIN and grant.office_id is None:
                predicates.append(RosterAssignment.organization_id == ctx.organization_id)
                break
            offices = {grant.office_id} if grant.office_id else ctx.employee_office_ids
            site = RosterAssignment.office_id.in_(offices)
            if grant.name in {HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, KORLAP}:
                predicates.append(site)
            elif grant.name in {SQUAD_LEADER, SUPERVISOR} and ctx.employee_id:
                predicates.append(and_(
                    site, Employee.manager_id == ctx.employee_id, Employee.service_line == service,
                    RosterAssignment.service_line == service,
                    RosterAssignment.service_line == ("security" if grant.name == SQUAD_LEADER else "cleaning"),
                ))
        if not predicates:
            return []
        stmt = stmt.where(RosterAssignment.organization_id == ctx.organization_id, or_(*predicates))
    if office_id:
        await _get_office(db, ctx, office_id)
        stmt = stmt.where(RosterAssignment.office_id == office_id)
    if post_id:
        stmt = stmt.where(RosterAssignment.post_id == post_id)
    if duty_date:
        stmt = stmt.where(RosterAssignment.duty_date == duty_date)
    if employee_id:
        stmt = stmt.where(RosterAssignment.employee_id == employee_id)
    rows = (await db.execute(stmt.add_columns(Employee.full_name).join(
        Employee, (RosterAssignment.employee_id == Employee.id) &
        (RosterAssignment.organization_id == Employee.organization_id)
    ).order_by(RosterAssignment.planned_start.asc()))).all()
    for row, name in rows:
        row.employee_name = name
    return [row for row, _ in rows]


async def _can_view_relief(db, ctx, assignment, handover):
    if not handover or not handover.metadata_json.get("midshift"):
        return True
    ids = {assignment.employee_id, handover.incoming_employee_id}
    if ctx.employee_id and ctx.employee_id in ids and not ctx.is_client_viewer:
        return True
    from app.schedules.services import shift_matrix_service as matrix

    try:
        office = await matrix._office_in_scope(db, ctx, assignment.office_id)
    except (ForbiddenError, NotFoundError):
        return False
    scope = matrix._employee_scope(ctx, office).subquery()
    return set(await db.scalars(select(scope.c.id).where(scope.c.id.in_(ids)))) == ids


async def get_handover_status(db: AsyncSession, ctx: TenantContext, assignment_id: UUID) -> RosterHandover | None:
    assignment = await db.get(RosterAssignment, assignment_id)
    if not assignment:
        raise NotFoundError("Roster assignment not found")
    if not ctx.can_access_office(assignment.organization_id, assignment.office_id):
        raise ForbiddenError("Office scope required")
    handover = await _latest_handover(db, assignment_id)
    if not await _can_view_relief(db, ctx, assignment, handover):
        raise ForbiddenError("Penugasan di luar tim Anda.")
    if not (ctx.roles & (MANAGE_ROLES | {SUPERVISOR})) and (
        ctx.employee_id is None or (
            ctx.employee_id != assignment.employee_id
            and (handover is None or ctx.employee_id != handover.incoming_employee_id)
        )
    ):
        raise ForbiddenError("Handover participants only")
    return handover


async def _attendance_assignment(db: AsyncSession, record):
    stmt = select(RosterAssignment, RosterPost).join(
        RosterPost, RosterPost.id == RosterAssignment.post_id
    ).where(
        RosterAssignment.organization_id == record.organization_id,
        RosterAssignment.office_id == record.office_id,
        RosterAssignment.employee_id == record.employee_id,
        RosterAssignment.status.in_(["assigned", "checked_in", "checked_out"]),
    )
    if record.roster_assignment_id:
        stmt = stmt.where(RosterAssignment.id == record.roster_assignment_id)
    linked = (await db.execute(stmt.where(
        RosterAssignment.attendance_record_id == record.id
    ).with_for_update(of=RosterAssignment))).first()
    if linked:
        return linked
    if record.actual_check_in is None or record.attendance_date is None:
        return None
    check_in = record.actual_check_in
    candidates = (await db.execute(stmt.where(
        RosterAssignment.attendance_record_id.is_(None),
        RosterAssignment.duty_date == record.attendance_date,
        RosterAssignment.planned_start <= check_in + timedelta(hours=2),
        RosterAssignment.planned_end > check_in,
    ).order_by(RosterAssignment.id).with_for_update(of=RosterAssignment))).all()
    if record.shift_id:
        matching = [row for row in candidates if row[0].shift_id == record.shift_id]
        candidates = matching or [row for row in candidates if row[0].shift_id is None]
    if len(candidates) == 1:
        return candidates[0]
    if len(candidates) > 1 and any(post.require_handover_for_checkout for _, post in candidates):
        raise ConflictError("Multiple posts match this attendance record. Ask your supervisor to correct the roster")
    return None


async def sync_roster_attendance(db: AsyncSession, record, *, checked_out: bool = False) -> None:
    match = await _attendance_assignment(db, record)
    if match is None:
        return
    assignment, _ = match
    record.roster_assignment_id = assignment.id
    assignment.attendance_record_id = record.id
    if checked_out:
        assignment.status = "checked_out"
    elif assignment.status == "assigned":
        assignment.status = "checked_in"


async def _latest_handover(db: AsyncSession, assignment_id: UUID) -> RosterHandover | None:
    return await db.scalar(
        select(RosterHandover).where(RosterHandover.outgoing_assignment_id == assignment_id)
        .order_by(RosterHandover.requested_at.desc(), RosterHandover.id.desc()).limit(1)
    )


async def _next_assignment(db: AsyncSession, assignment: RosterAssignment) -> RosterAssignment | None:
    return await db.scalar(select(RosterAssignment).where(
        RosterAssignment.organization_id == assignment.organization_id,
        RosterAssignment.office_id == assignment.office_id,
        RosterAssignment.post_id == assignment.post_id,
        RosterAssignment.employee_id != assignment.employee_id,
        RosterAssignment.status.in_(["assigned", "checked_in"]),
        RosterAssignment.planned_start >= assignment.planned_end,
        RosterAssignment.planned_start <= assignment.planned_end + timedelta(hours=4),
    ).order_by(RosterAssignment.planned_start, RosterAssignment.id).limit(1))


async def ensure_handover_for_checkout(db: AsyncSession, ctx: TenantContext, *, attendance_record, office: Office, override_reason: str | None = None, request: Request | None = None) -> RosterHandover | None:
    """Require acceptance or an audited override for posts configured to gate checkout."""
    match = await _attendance_assignment(db, attendance_record)
    if match is None:
        return None
    assignment, post = match
    if not post.require_handover_for_checkout:
        return None
    now = _utcnow()
    handover = await _latest_handover(db, assignment.id)
    if handover and handover.status in {"completed", "overridden"}:
        return handover
    if override_reason:
        if handover and handover.metadata_json.get("midshift"):
            raise ConflictError("Serah terima pergantian harus diterima oleh pengganti.")
        if not (ctx.roles & OVERRIDE_ROLES):
            raise ForbiddenError("Handover override permission required")
        if not handover:
            handover = RosterHandover(
                organization_id=assignment.organization_id, office_id=assignment.office_id, post_id=assignment.post_id,
                outgoing_assignment_id=assignment.id, status="overridden", completed_at=now,
                override_reason=override_reason, override_by=ctx.user.id,
                override_role=next(iter(ctx.roles & OVERRIDE_ROLES), None),
            )
            db.add(handover)
            await db.flush()
        else:
            handover.status = "overridden"
            handover.completed_at = now
            handover.override_reason = override_reason
            handover.override_by = ctx.user.id
            handover.override_role = next(iter(ctx.roles & OVERRIDE_ROLES), None)
        override = CheckoutOverride(
            organization_id=assignment.organization_id, office_id=assignment.office_id,
            attendance_record_id=attendance_record.id, employee_id=attendance_record.employee_id,
            handover_id=handover.id, reason=override_reason, override_by=ctx.user.id,
            override_role=handover.override_role or "unknown",
        )
        db.add(override)
        await db.flush()
        await log_audit(db, ctx, action="roster.handover_overridden", resource_type="roster_handover", resource_id=handover.id,
                        organization_id=handover.organization_id, after={"status": handover.status, "reason": override_reason}, request=request)
        return handover

    raise ConflictError("Handover required before checkout: the incoming guard must accept the handover")


async def list_handover_cards(db: AsyncSession, ctx: TenantContext, *, team: bool) -> list[dict]:
    if ctx.is_client_viewer:
        raise ForbiddenError("Handover access permission required")
    if team and not (ctx.roles & (MANAGE_ROLES | {SUPERVISOR})):
        raise ForbiddenError("Handover team permission required")
    if not team and ctx.employee_id is None:
        return []
    now = _utcnow()
    stmt = select(RosterAssignment, RosterPost, Employee.full_name).join(
        RosterPost, RosterPost.id == RosterAssignment.post_id
    ).join(Employee, Employee.id == RosterAssignment.employee_id).where(
        or_(
            RosterAssignment.service_line == "security",
            select(RosterHandover.id).where(
                RosterHandover.outgoing_assignment_id == RosterAssignment.id,
                RosterHandover.metadata_json["midshift"].as_boolean().is_(True),
            ).exists(),
        ),
        RosterAssignment.status.in_(["checked_in", "checked_out"]),
        RosterAssignment.planned_start <= now,
        RosterAssignment.planned_end >= now - timedelta(days=1),
    )
    if not ctx.is_super_admin:
        stmt = stmt.where(RosterAssignment.organization_id.in_(ctx.organization_ids))
    if not ctx.is_super_admin and HR_ADMIN not in ctx.roles:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if not allowed:
            return []
        stmt = stmt.where(RosterAssignment.office_id.in_(allowed))
    cards = []
    for assignment, post, outgoing_name in (await db.execute(stmt.order_by(RosterAssignment.planned_end))).all():
        if not ctx.can_access_office(assignment.organization_id, assignment.office_id):
            continue
        handover = await _latest_handover(db, assignment.id)
        if team and not await _can_view_relief(db, ctx, assignment, handover):
            continue
        incoming = (
            await db.get(RosterAssignment, handover.incoming_assignment_id)
            if handover and handover.incoming_assignment_id else await _next_assignment(db, assignment)
        )
        outgoing_self = ctx.employee_id == assignment.employee_id
        incoming_self = incoming is not None and ctx.employee_id == incoming.employee_id
        if not (team or outgoing_self or incoming_self):
            continue
        status = handover.status if handover else None
        incoming_ready = incoming is not None and incoming.status == "checked_in"
        incoming_employee = await db.get(Employee, incoming.employee_id) if incoming else None
        visitors = [] if team or assignment.service_line != "security" else (await db.scalars(
            select(VisitorLog).where(
                VisitorLog.organization_id == assignment.organization_id,
                VisitorLog.office_id == assignment.office_id,
                VisitorLog.checked_out_at.is_(None),
            ).order_by(VisitorLog.checked_in_at, VisitorLog.id)
        )).all()
        open_patrols = int(await db.scalar(select(func.count()).select_from(PatrolRouteAssignment).where(
            PatrolRouteAssignment.organization_id == assignment.organization_id,
            PatrolRouteAssignment.office_id == assignment.office_id,
            PatrolRouteAssignment.employee_id == assignment.employee_id,
            PatrolRouteAssignment.duty_date == assignment.duty_date,
            PatrolRouteAssignment.finalized_at.is_(None),
        )) or 0)
        incident_count = int(await db.scalar(select(func.count()).select_from(PatrolScan).where(
            PatrolScan.organization_id == assignment.organization_id,
            PatrolScan.office_id == assignment.office_id,
            PatrolScan.finding_status == "incident",
            PatrolScan.scanned_at >= assignment.planned_start,
            PatrolScan.scanned_at <= assignment.planned_end,
        )) or 0)
        cards.append({
            "assignment_id": assignment.id,
            "post_name": post.name,
            "outgoing_name": outgoing_name,
            "incoming_name": incoming_employee.full_name if incoming_employee else None,
            "planned_end": assignment.planned_end,
            "incoming_ready": incoming_ready,
            "required_for_checkout": post.require_handover_for_checkout,
            "status": status or ("ready" if incoming_ready else "waiting_replacement"),
            "can_submit": outgoing_self and (assignment.status == "checked_in"
                or (handover is not None and handover.metadata_json.get("midshift") is True))
                and incoming_ready and status in {None, "cancelled"},
            "can_respond": incoming_self and incoming_ready and status == "pending",
            "notes": handover.notes if handover else None,
            "correction_reason": handover.metadata_json.get("correction_reason") if handover else None,
            "visitors": [{"name": visit.visitor_name, "checked_in_at": visit.checked_in_at} for visit in visitors],
            "open_patrols": open_patrols,
            "incident_count": incident_count,
        })
    return cards


async def update_handover(db: AsyncSession, ctx: TenantContext, assignment_id: UUID, payload, request=None):
    ctx.assert_read_only()
    if ctx.employee_id is None:
        raise ForbiddenError("Employee context required")
    assignment = await db.scalar(
        select(RosterAssignment).where(
            RosterAssignment.id == assignment_id,
            RosterAssignment.organization_id == ctx.organization_id,
        ).with_for_update()
    )
    if assignment is None:
        raise NotFoundError("Roster assignment not found")
    _assert_office_scope(ctx, assignment.organization_id, assignment.office_id)
    handover = await _latest_handover(db, assignment.id)
    if payload.action == "submit":
        if assignment.employee_id != ctx.employee_id:
            raise ForbiddenError("Only the outgoing guard can submit this handover")
        if handover and handover.status == "pending":
            return handover
        if handover and handover.status == "cancelled" and handover.metadata_json.get("midshift"):
            incoming = await db.get(RosterAssignment, handover.incoming_assignment_id)
            if not incoming or incoming.status != "checked_in":
                raise ConflictError("Penerima belum masuk.")
            handover.status = "pending"
            handover.notes = payload.notes
            await log_audit(db, ctx, action="roster.handover_resubmitted",
                            resource_type="roster_handover", resource_id=handover.id,
                            organization_id=assignment.organization_id, request=request)
            return handover
        if assignment.status != "checked_in" or (handover and handover.status not in {"cancelled"}):
            raise ConflictError("This handover cannot be submitted")
        incoming = await _next_assignment(db, assignment)
        if incoming is None or incoming.status != "checked_in":
            raise ConflictError("The incoming guard has not checked in")
        handover = RosterHandover(
            organization_id=assignment.organization_id, office_id=assignment.office_id,
            post_id=assignment.post_id, outgoing_assignment_id=assignment.id,
            incoming_assignment_id=incoming.id, incoming_employee_id=incoming.employee_id,
            status="pending", notes=payload.notes,
        )
        db.add(handover)
    else:
        if handover is None or handover.incoming_employee_id != ctx.employee_id:
            raise ForbiddenError("Only the assigned incoming guard can respond")
        expected_status = "completed" if payload.action == "accept" else "cancelled"
        if handover.status == expected_status:
            return handover
        incoming = await db.get(RosterAssignment, handover.incoming_assignment_id)
        if handover.status != "pending" or incoming is None or incoming.status != "checked_in":
            raise ConflictError("This handover can no longer be accepted or corrected")
        handover.status = expected_status
        if payload.action == "accept":
            handover.completed_at = _utcnow()
        else:
            handover.metadata_json = {**handover.metadata_json, "correction_reason": payload.notes}
    await db.flush()
    await log_audit(
        db, ctx, action=f"roster.handover_{payload.action}", resource_type="roster_handover",
        resource_id=handover.id, organization_id=assignment.organization_id,
        after={"status": handover.status, "notes": payload.notes}, request=request,
    )
    return handover


async def override_handover(db: AsyncSession, ctx: TenantContext, assignment_id: UUID, payload, request: Request | None = None) -> RosterHandover:
    if not (ctx.roles & OVERRIDE_ROLES):
        raise ForbiddenError("Handover override permission required")
    ctx.assert_read_only()
    assignment = await db.scalar(select(RosterAssignment).where(RosterAssignment.id == assignment_id).with_for_update())
    if not assignment:
        raise NotFoundError("Roster assignment not found")
    if not ctx.can_access_office(assignment.organization_id, assignment.office_id):
        raise ForbiddenError("Office scope required")
    handover = await get_handover_status(db, ctx, assignment_id)
    if handover and handover.metadata_json.get("midshift"):
        raise ConflictError("Serah terima pergantian harus diterima oleh pengganti.")
    now = _utcnow()
    if not handover:
        handover = RosterHandover(
            organization_id=assignment.organization_id, office_id=assignment.office_id, post_id=assignment.post_id,
            outgoing_assignment_id=assignment.id, incoming_employee_id=payload.incoming_employee_id,
            status="overridden", completed_at=now, override_reason=payload.reason, override_by=ctx.user.id,
            override_role=next(iter(ctx.roles & OVERRIDE_ROLES), None),
        )
        db.add(handover)
    else:
        handover.status = "overridden"
        handover.completed_at = now
        handover.override_reason = payload.reason
        handover.override_by = ctx.user.id
        handover.override_role = next(iter(ctx.roles & OVERRIDE_ROLES), None)
        if payload.incoming_employee_id:
            handover.incoming_employee_id = payload.incoming_employee_id
    await db.flush()
    await log_audit(db, ctx, action="roster.handover_overridden", resource_type="roster_handover", resource_id=handover.id,
                    organization_id=handover.organization_id, after={"status": handover.status}, request=request)
    return handover


async def create_bko(db: AsyncSession, ctx: TenantContext, payload, request: Request | None = None, *, propose=False, approval=None, authorization=None):
    if not (ctx.roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER}) and not (
            SUPERVISOR in ctx.roles and (propose or approval)) and authorization is None:
        raise ForbiddenError("BKO assignment permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    if not post or post.office_id != office.id:
        raise ValidationError("Post does not belong to office")
    existing = await db.scalar(select(BkoAssignment).where(BkoAssignment.office_id == office.id, BkoAssignment.idempotency_key == payload.idempotency_key))
    if existing:
        if authorization or propose or approval or existing.replacement_employee_id != payload.replacement_employee_id or existing.post_id != post.id:
            raise ConflictError("Referensi BKO sudah digunakan.")
        existing.duplicate = True  # transient attribute for response
        return existing
    replacement = await db.get(Employee, payload.replacement_employee_id)
    if not replacement or replacement.organization_id != office.organization_id:
        raise ValidationError("Replacement employee not found in organization")
    contract = None
    driver_terms = None
    if "driver" in {post.service_line, replacement.service_line}:
        org = await require_enabled(db, office.organization_id)
        from app.driver.placements import at_site
        async def client_for(person):
            p, contract = await at_site(db, office.organization_id, person, office.id, payload.duty_date, planned=True)
            if org.driver_outsourcing and person == replacement.id:
                from app.driver.outsourcing import require_qualified
                await require_qualified(db, ctx, contract, person, payload.duty_date)
            return p.client_id if p else None
        if (replacement.status != "active" or replacement.deleted_at or replacement.employment_status != "active"
                or replacement.id == payload.replaces_employee_id):
            raise ValidationError("Pilih pengganti Driver aktif yang berbeda.")
        target = await client_for(replacement.id)
        if org.driver_outsourcing:
            from app.driver.outsourcing import effective
            from app.models.entities import LeaveAbsence
            _, contract = await at_site(db,org.id,replacement.id,office.id,payload.duty_date,planned=True)
            if not payload.replaces_employee_id:
                raise ValidationError("BKO Driver harus merujuk tugas asal.")
            if payload.planned_start.tzinfo is None or payload.planned_end.tzinfo is None:
                raise ValidationError("Zona waktu BKO diperlukan.")
            if await db.scalar(select(LeaveAbsence.id).where(LeaveAbsence.organization_id==org.id,
                LeaveAbsence.employee_id==replacement.id,LeaveAbsence.status=="approved",
                LeaveAbsence.start_date<=payload.duty_date,LeaveAbsence.end_date>=payload.duty_date).limit(1)):
                raise ConflictError("Pengganti sedang izin atau cuti.")
            driver_terms = effective(contract, payload.duty_date) or {}
            required = driver_terms.get("bko_approval", False)
            if required and not (propose or approval):
                raise ConflictError("Persetujuan PIC untuk BKO diperlukan.")
            if propose and not required:
                raise ConflictError("Kontrak ini tidak memerlukan persetujuan BKO.")
            if approval and (approval.contract_id != contract.id or approval.state != "approved"
                    or approval.kind != "bko" or approval.organization_id != org.id
                    or approval.data["proposal"] != payload.model_dump(mode="json")):
                raise ForbiddenError("Persetujuan tidak cocok dengan BKO.")
        if payload.replaces_employee_id and target != await client_for(payload.replaces_employee_id):
            raise ForbiddenError("Pengganti harus dari klien yang sama.")
        if post.service_line != replacement.service_line:
            raise ValidationError("Pengganti harus sesuai dengan layanan Driver")
    if (propose or approval) and not contract:
        raise ForbiddenError("Persetujuan hanya untuk kontrak Driver.")
    if payload.replaces_employee_id:
        replaced = await db.get(Employee, payload.replaces_employee_id)
        if not replaced or replaced.organization_id != office.organization_id:
            raise ValidationError("Replaced employee not found in organization")
    await db.execute(select(Employee.id).where(Employee.id == replacement.id).with_for_update())
    if post.service_line != "driver":
        from app.roster.bko_api import guard_activation
        await guard_activation(db, ctx, office, post, payload, authorization)
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, office.organization_id, replacement.id, post.service_line, office.id, post.id, payload.duty_date, start=payload.planned_start, zone=office.timezone)
    start, end = payload.planned_start, payload.planned_end
    if driver_terms is not None:
        from app.driver.schedule import require_daily_availability

        from app.driver.outsourcing import DEFAULT_BKO_REST_MINUTES

        rest = timedelta(minutes=driver_terms.get("bko_rest_minutes", DEFAULT_BKO_REST_MINUTES))
        start = start.astimezone(timezone.utc) - rest
        end = end.astimezone(timezone.utc) + rest
        await require_daily_availability(db, office.organization_id, replacement.id, start, end)
    conflict = await db.scalar(select(RosterAssignment.id).where(
        RosterAssignment.organization_id == office.organization_id,
        RosterAssignment.employee_id == replacement.id,
        RosterAssignment.status.in_(["assigned", "checked_in", "checked_out", "completed", "missed"]),
        RosterAssignment.planned_start < end,
        RosterAssignment.planned_end > start,
    ))
    if conflict:
        raise ConflictError("Replacement employee has conflicting assignment")
    from app.models.entities import EmployeeOffice
    origin = await db.scalar(select(EmployeeOffice.office_id).where(
        EmployeeOffice.employee_id == replacement.id, EmployeeOffice.is_primary.is_(True),
        EmployeeOffice.organization_id == office.organization_id))
    if payload.replaces_employee_id:
        original = await db.scalar(select(RosterAssignment).where(
            RosterAssignment.post_id == post.id, RosterAssignment.employee_id == payload.replaces_employee_id,
            RosterAssignment.office_id == office.id, RosterAssignment.duty_date == payload.duty_date,
            RosterAssignment.planned_start == payload.planned_start,
            RosterAssignment.planned_end == payload.planned_end,
            RosterAssignment.status == "assigned", RosterAssignment.attendance_record_id.is_(None),
        ).with_for_update())
        if not original or original.source == "relief" or (authorization and original.id != payload.assignment_id):
            raise ConflictError("Penugasan asal tidak cocok atau sudah dimulai")
        if payload.shift_id and payload.shift_id != original.shift_id:
            raise ValidationError("Shift harus mengikuti penugasan asal")
        shift_id = (await _site_shift(db, office, original.shift_id, replacement=True)
                    if original.shift_id else None)
        if post.service_line == "driver" and original.driver_location:
            location_rule = original.driver_location
        else:
            location_rule = None
        if contract:
            from app.driver.portal import main_users
            from app.driver.operations import notify
            from app.models.entities import DriverFile
            if original.service_line != "driver" or original.organization_id != org.id or original.planned_end <= _utcnow():
                raise ConflictError("Tugas Driver tidak tersedia.")
            recipients = await main_users(db,org.id,str(contract.client_company_id),office.id)
            if propose:
                if not recipients:
                    raise ConflictError("Tetapkan PIC Utama untuk persetujuan BKO.")
                if await db.scalar(select(DriverFile.id).where(DriverFile.organization_id==org.id,
                    DriverFile.contract_id==contract.id,DriverFile.kind=="bko",
                    DriverFile.data["original"].as_string()==str(original.id),
                    DriverFile.state.in_(("pic","approved"))).limit(1)):
                    raise ConflictError("Usulan BKO untuk tugas ini masih aktif.")
                await notify(db,org,recipients,f"driver-bko-request:{original.id}:{replacement.id}",
                    "Usulan BKO Driver menunggu persetujuan PIC Utama.")
                return DriverFile(organization_id=org.id,contract_id=contract.id,kind="bko",state="pic",
                    data=dict(proposal=payload.model_dump(mode="json"),original=str(original.id),
                        name=f"{replaced.full_name} → {replacement.full_name}",date=str(payload.duty_date),
                        start=original.planned_start.isoformat(),end=original.planned_end.isoformat()),history=[])
            if approval and approval.data["original"] != str(original.id):
                raise ConflictError("Penugasan asal telah berubah.")
            await notify(db,org,recipients,f"driver-bko:{original.id}",
                "Pengganti Driver telah ditugaskan. Periksa jadwal.")
        original.status = "replaced"
        await db.flush()
    else:
        shift_id = await _site_shift(db, office, payload.shift_id)
    bko = BkoAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id,
        replaces_employee_id=payload.replaces_employee_id, replacement_employee_id=replacement.id,
        shift_id=shift_id, duty_date=payload.duty_date, planned_start=payload.planned_start,
        planned_end=payload.planned_end, reason=payload.reason, idempotency_key=payload.idempotency_key,
        created_by=ctx.user.id, metadata_json={"origin": str(origin) if origin else None},
    )
    if post.service_line != "driver":
        bko.metadata_json = {
            **bko.metadata_json,
            "kind": "replacement" if payload.replaces_employee_id else "additional",
            "needed_delta": 0 if payload.replaces_employee_id else 1,
            "emergency": bool(authorization and payload.emergency),
            "request_id": str(authorization.id) if authorization else None,
        }
    db.add(bko)
    await db.flush()
    from app.site_clients.lifecycle import duty_allowed
    await duty_allowed(db, office, post.service_line, payload.duty_date)
    # create roster assignment sourced from BKO
    assignment = RosterAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id, employee_id=replacement.id,
        shift_id=shift_id, service_line=post.service_line, duty_date=payload.duty_date,
        planned_start=payload.planned_start, planned_end=payload.planned_end, status="assigned",
        driver_location=location_rule if payload.replaces_employee_id else None,
        source="bko", bko_assignment_id=bko.id, notes=payload.reason, created_by=ctx.user.id,
    )
    db.add(assignment)
    await db.flush()
    await log_audit(db, ctx, action="roster.bko_created", resource_type="bko_assignment", resource_id=bko.id,
                    organization_id=bko.organization_id, after={"office_id": str(office.id), "post_id": str(post.id), "replacement_employee_id": str(replacement.id)}, request=request)
    bko.duplicate = False
    return bko
