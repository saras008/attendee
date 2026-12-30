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
    if not ctx.can_access_employee(emp.organization_id, emp.id, emp.manager_id):
        # managers with office scope can assign within scope
        if not (ctx.can_manage_office(office.organization_id, office.id) or (ctx.roles & {BUJP_ADMIN, SQUAD_LEADER, KORLAP})):
            raise ForbiddenError("Employee scope required")
    await db.execute(select(Employee.id).where(Employee.id == emp.id).with_for_update())
    await db.execute(select(RosterPost.id).where(RosterPost.id == post.id).with_for_update())
    overlap = await db.scalar(select(RosterAssignment.id).where(
        or_(RosterAssignment.post_id == post.id, RosterAssignment.employee_id == emp.id),
        RosterAssignment.status.in_(["assigned", "checked_in", "checked_out", "completed", "missed"]),
        RosterAssignment.planned_start < payload.planned_end,
        RosterAssignment.planned_end > payload.planned_start,
    ))
    if overlap:
        raise ConflictError("Conflicting assignment exists for post/time window")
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
    if ctx.is_super_admin:
        pass
    elif ctx.roles & {HR_ADMIN}:
        stmt = stmt.where(RosterAssignment.organization_id.in_(ctx.organization_ids))
    else:
        allowed = ctx.office_ids or ctx.employee_office_ids
        if ctx.employee_id and not (ctx.roles & {OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER, KORLAP, SUPERVISOR}):
            stmt = stmt.where(RosterAssignment.employee_id == ctx.employee_id)
        elif allowed:
            stmt = stmt.where(RosterAssignment.office_id.in_(allowed))
        else:
            return []
    if office_id:
        await _get_office(db, ctx, office_id)
        stmt = stmt.where(RosterAssignment.office_id == office_id)
    if post_id:
        stmt = stmt.where(RosterAssignment.post_id == post_id)
    if duty_date:
        stmt = stmt.where(RosterAssignment.duty_date == duty_date)
    if employee_id:
        stmt = stmt.where(RosterAssignment.employee_id == employee_id)
    return list((await db.scalars(stmt.order_by(RosterAssignment.planned_start.asc()))).all())


async def get_handover_status(db: AsyncSession, ctx: TenantContext, assignment_id: UUID) -> RosterHandover | None:
    assignment = await db.get(RosterAssignment, assignment_id)
    if not assignment:
        raise NotFoundError("Roster assignment not found")
    if not ctx.can_access_office(assignment.organization_id, assignment.office_id):
        raise ForbiddenError("Office scope required")
    handover = await _latest_handover(db, assignment_id)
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
        RosterAssignment.service_line == "security",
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
        visitors = [] if team else (await db.scalars(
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
            "can_submit": outgoing_self and assignment.status == "checked_in"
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


async def create_bko(db: AsyncSession, ctx: TenantContext, payload, request: Request | None = None) -> BkoAssignment:
    if not (ctx.roles & {SUPER_ADMIN, HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN, SQUAD_LEADER}):
        raise ForbiddenError("BKO assignment permission required")
    ctx.assert_read_only()
    office = await _get_office(db, ctx, payload.office_id)
    post = await db.get(RosterPost, payload.post_id)
    if not post or post.office_id != office.id:
        raise ValidationError("Post does not belong to office")
    existing = await db.scalar(select(BkoAssignment).where(BkoAssignment.office_id == office.id, BkoAssignment.idempotency_key == payload.idempotency_key))
    if existing:
        existing.duplicate = True  # transient attribute for response
        return existing
    replacement = await db.get(Employee, payload.replacement_employee_id)
    if not replacement or replacement.organization_id != office.organization_id:
        raise ValidationError("Replacement employee not found in organization")
    if payload.replaces_employee_id:
        replaced = await db.get(Employee, payload.replaces_employee_id)
        if not replaced or replaced.organization_id != office.organization_id:
            raise ValidationError("Replaced employee not found in organization")
    await db.execute(select(Employee.id).where(Employee.id == replacement.id).with_for_update())
    conflict = await db.scalar(select(RosterAssignment.id).where(
        RosterAssignment.employee_id == replacement.id,
        RosterAssignment.status.in_(["assigned", "checked_in", "checked_out", "completed", "missed"]),
        RosterAssignment.planned_start < payload.planned_end,
        RosterAssignment.planned_end > payload.planned_start,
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
        if not original:
            raise ConflictError("Penugasan asal tidak cocok atau sudah dimulai")
        original.status = "replaced"
        await db.flush()
    bko = BkoAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id,
        replaces_employee_id=payload.replaces_employee_id, replacement_employee_id=replacement.id,
        shift_id=payload.shift_id, duty_date=payload.duty_date, planned_start=payload.planned_start,
        planned_end=payload.planned_end, reason=payload.reason, idempotency_key=payload.idempotency_key,
        created_by=ctx.user.id, metadata_json={"origin": str(origin) if origin else None},
    )
    db.add(bko)
    await db.flush()
    # create roster assignment sourced from BKO
    assignment = RosterAssignment(
        organization_id=office.organization_id, office_id=office.id, post_id=post.id, employee_id=replacement.id,
        shift_id=payload.shift_id, service_line=post.service_line, duty_date=payload.duty_date,
        planned_start=payload.planned_start, planned_end=payload.planned_end, status="assigned",
        source="bko", bko_assignment_id=bko.id, notes=payload.reason, created_by=ctx.user.id,
    )
    db.add(assignment)
    await db.flush()
    await log_audit(db, ctx, action="roster.bko_created", resource_type="bko_assignment", resource_id=bko.id,
                    organization_id=bko.organization_id, after={"office_id": str(office.id), "post_id": str(post.id), "replacement_employee_id": str(replacement.id)}, request=request)
    bko.duplicate = False
    return bko
