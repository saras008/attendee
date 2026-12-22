from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy import func, or_, select

from app.cleaning import shift_board, standards
from app.cleaning.schemas import CleaningReviewPolicy
from app.core.exceptions import ForbiddenError
from app.models.entities import CleaningActivity, CleaningArea, CleaningAreaAssignment, CleaningStandardRollout, CleaningStandardVersion, ClientCompany, ClientServiceContract, RosterAssignment
from app.permissions.context import HR_ADMIN
from app.schedules.services.shift_matrix_service import can_decide_exceptions, scheduling_offices
from app.services.audit_service import log_audit


async def update_policy(db, ctx, office_id: UUID, payload: CleaningReviewPolicy, request):
    ctx.assert_read_only()
    office = await shift_board._office(db, ctx, office_id)
    if not can_decide_exceptions(ctx, office):
        raise ForbiddenError("Kebijakan inspeksi memerlukan akses HR.")
    before = office.cleaning_priority_hr_review
    office.cleaning_priority_hr_review = payload.require_hr_for_priority
    await log_audit(db, ctx, action="cleaning.review_policy_changed", resource_type="office",
                    resource_id=office.id, organization_id=office.organization_id,
                    before={"require_hr_for_priority": before}, after=payload.model_dump(), request=request)
    return payload


async def summary(db, ctx, duty_date: date, *, client=None, office_id=None, page=None, page_size=15):
    if not (ctx.is_super_admin or HR_ADMIN in ctx.roles):
        raise ForbiddenError("Ringkasan lintas lokasi memerlukan akses HR.")
    offices = [office for office in await scheduling_offices(db, ctx)
               if office.status == "active" and can_decide_exceptions(ctx, office)]
    if office_id:
        offices = [office for office in offices if office.id == office_id]
    contracts = (await db.execute(select(ClientServiceContract.office_id, ClientCompany.name)
        .join(ClientCompany, ClientCompany.id == ClientServiceContract.client_company_id)
        .where(ClientServiceContract.office_id.in_([office.id for office in offices]),
               ClientServiceContract.status == "active", ClientServiceContract.service_line == "cleaning",
               ClientServiceContract.start_date <= duty_date,
               or_(ClientServiceContract.end_date.is_(None), ClientServiceContract.end_date >= duty_date)))).all()
    clients = {}
    for site, name in contracts:
        clients.setdefault(site, set()).add(name)
    if client and client.strip():
        offices = [office for office in offices if any(client.strip().casefold() in name.casefold()
                                                      for name in clients.get(office.id, ()))]
    offices.sort(key=lambda office: (office.name.casefold(), office.id))
    total = len(offices)
    if page is not None:
        offices = offices[(page - 1) * page_size:page * page_size]
    now = datetime.now(timezone.utc)
    summaries = []
    findings = {}
    records = (await db.execute(select(
        CleaningAreaAssignment.office_id, CleaningArea.id, CleaningArea.name, CleaningActivity,
        RosterAssignment.duty_date, RosterAssignment.shift_id,
    ).join(CleaningAreaAssignment, CleaningAreaAssignment.id == CleaningActivity.area_assignment_id)
      .join(CleaningArea, CleaningArea.id == CleaningAreaAssignment.cleaning_area_id)
      .join(RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id)
      .where(CleaningAreaAssignment.office_id.in_([office.id for office in offices]),
             RosterAssignment.duty_date.between(duty_date - timedelta(days=6), duty_date),
             CleaningActivity.activity_type.in_(("issue", "inspection")))
      .order_by(RosterAssignment.duty_date.desc(), CleaningActivity.created_at.desc()))).all()
    for office_id, area_id, name, activity, day, shift_id in records:
        if activity.activity_type == "inspection" and activity.payload.get("decision") != "rework":
            continue
        by_area = findings.setdefault(office_id, {})
        entry = by_area.setdefault(area_id, dict(
            area_id=area_id, area_name=name, duty_date=day, shift_id=shift_id, count=0,
        ))
        entry["count"] += 1

    for office in offices:
        if page is not None:
            await standards.activate_due(db, office)
        board = await shift_board.board(db, ctx, office.id, duty_date)
        area_names = {area.id: area.name for area in board.areas}
        active = [item for item in board.assignments if not item.replaced_at]
        shifts = {worker.shift_id: worker.shift_name for worker in board.workers}
        covered = {(item.shift_id, item.area_id) for item in active if not item.on_leave}
        issues = []
        by_employee = {}
        for task in active:
            for employee_id in {member.employee_id for member in task.members} or {task.employee_id}:
                by_employee.setdefault(employee_id, []).append(task)
        collisions = set()
        for tasks in by_employee.values():
            latest = None
            for task in sorted(tasks, key=lambda task: task.planned_start):
                if latest and task.planned_start < latest.planned_end:
                    collisions.update((latest.id, task.id))
                if latest is None or task.planned_end > latest.planned_end:
                    latest = task

        for shift_id, shift_name in shifts.items():
            for area in board.areas:
                if not area.is_floor and (area.is_priority or area.parent_area_id) and (shift_id, area.id) not in covered:
                    issues.append(dict(
                        kind="unassigned", duty_date=duty_date, shift_id=shift_id, shift_name=shift_name,
                        area_id=area.id, area_name=area.name,
                    ))
        unassigned = {(str(row["area_id"]), str(row["shift_id"])) for row in issues}
        areas_by_id = {str(area.id): area for area in board.areas}
        for item in board.pending_packages:
            key = (item["area_id"], item["shift_id"])
            if key not in unassigned:
                area = areas_by_id[key[0]]
                issues.append(dict(kind="unassigned", duty_date=duty_date, shift_id=key[1],
                                   area_id=area.id, area_name=area.name, reason=item.get("reason")))
        for task in active:
            item = dict(
                duty_date=duty_date, shift_id=task.shift_id, shift_name=shifts.get(task.shift_id),
                area_id=task.area_id, area_name=area_names.get(task.area_id), employee_name=task.employee_name,
            )
            if len(task.members or [task.employee_id]) < task.workers_required or task.on_leave:
                issues.append(dict(kind="understaffed", **item))
            if task.id in collisions:
                issues.append(dict(kind="conflict", **item))
            if task.inspection_required and task.inspection_status == "pending":
                issues.append(dict(kind="inspection_pending", **item))
            if task.planned_end < now and (task.work_status != "completed" or task.inspection_status == "rework"):
                issues.append(dict(kind="overdue", **item))
            if task.inspection_status == "awaiting_hr":
                issues.append(dict(kind="awaiting_hr", **item))
        for entry in findings.get(office.id, {}).values():
            if entry["count"] >= 2:
                issues.append(dict(kind="repeated", **entry))
        if page is not None:
            active_standards = (await db.execute(select(
                CleaningStandardRollout.template_id, func.max(CleaningStandardRollout.version),
            ).where(CleaningStandardRollout.office_id == office.id, CleaningStandardRollout.status == "active",
                    CleaningStandardRollout.effective_date <= duty_date)
              .group_by(CleaningStandardRollout.template_id))).all()
            rollouts = await standards.site_rollouts(db, office)
            latest = dict((await db.execute(select(CleaningStandardVersion.template_id, func.max(CleaningStandardVersion.version))
                          .where(CleaningStandardVersion.template_id.in_({row["template_id"] for row in rollouts}))
                          .group_by(CleaningStandardVersion.template_id))).all())
            applied = dict(active_standards)
            for versioned in {row["template_id"]: row["template_name"] for row in rollouts}.items():
                template_id, name = versioned
                if applied.get(template_id, 0) < latest[template_id]:
                    issues.append(dict(kind="standard_outdated", duty_date=duty_date, shift_id=None,
                                       area_id=None, area_name=name))
            if not rollouts and (clients.get(office.id) or board.areas):
                issues.append(dict(kind="standard_missing", duty_date=duty_date, shift_id=None,
                                   area_id=None, area_name=office.name))
        summaries.append(dict(
            office_id=office.id, office_name=office.name, client_names=sorted(clients.get(office.id, ())), schedule_published=board.published,
            require_hr_for_priority=office.cleaning_priority_hr_review, issues=issues,
        ))
    rows = sorted(summaries, key=lambda entry: (-len(entry["issues"]), entry["office_name"].casefold()))
    if page is None:
        return rows
    return dict(items=rows, total=total, page=page, page_size=page_size, pages=(total + page_size - 1) // page_size)
