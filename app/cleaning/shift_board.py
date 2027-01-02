from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import Request
from sqlalchemy import delete, func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.cleaning import portfolio, service
from app.cleaning.inspection_state import inspection_status, latest_decision
from app.cleaning.schemas import (
    ChangeCleaningAssignment,
    ChangePackageMembers,
    CleaningShiftBoard,
    CopyCleaningAssignments,
    PublishedAreaAssignmentCreate,
    ShiftBoardAssignment,
    ShiftBoardWorker,
)
from app.core.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationError,
)
from app.models.entities import (
    CleaningActivity,
    CleaningArea,
    CleaningAreaAssignment,
    CleaningPackageMember,
    CleaningWeekPattern,
    CleaningWeekPatternRun,
    Employee,
    Office,
    RosterAssignment,
    RosterPost,
    Shift,
)
from app.permissions.context import TenantContext
from app.schedules.services import shift_matrix_service as matrix
from app.schedules.services.team_workflow import _timezone
from app.services.audit_service import log_audit


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


async def _office(db: AsyncSession, ctx: TenantContext, office_id: UUID) -> Office:
    office = await matrix._office_in_scope(db, ctx, office_id)
    if office.status != "active":
        raise NotFoundError("Lokasi aktif tidak ditemukan.")
    if not matrix._admin_scope(ctx):
        actor = await db.get(Employee, ctx.employee_id)
        if actor is None or actor.service_line != "cleaning":
            raise ForbiddenError("Akses penugasan area memerlukan cakupan Kebersihan.")
    return office


async def board(db: AsyncSession, ctx: TenantContext, office_id: UUID, duty_date: date) -> CleaningShiftBoard:
    office = await _office(db, ctx, office_id)
    scope = matrix._employee_scope(ctx, office, service_line="cleaning").subquery()
    employees = dict((await db.execute(select(scope.c.id, scope.c.full_name).order_by(scope.c.full_name))).all())
    week = await db.scalar(matrix._week_query(office, _monday(duty_date)))
    published = week is not None and week.status == "published"
    cells = await matrix._saved_cells(db, office, scope, duty_date, duty_date) if published else {}
    leave = await matrix._leave_days(db, scope, duty_date, duty_date)
    shifts = {shift.id: shift for shift in await db.scalars(select(Shift).where(
        Shift.organization_id == office.organization_id, Shift.office_id == office.id, Shift.id.in_({sid for ids in cells.values() for sid in ids}),
    ))}
    tz = _timezone(office)
    workers = []
    for employee_id, name in employees.items():
        for shift_id in cells.get((employee_id, duty_date), ()):
            shift = shifts.get(shift_id)
            if shift is None:
                continue
            start, end = matrix._window(duty_date, shift, tz)
            workers.append(ShiftBoardWorker(
                id=employee_id, name=name, shift_id=shift.id, shift_name=shift.name,
                planned_start=start, planned_end=end, on_leave=(employee_id, duty_date) in leave,
            ))
    areas = (await db.scalars(select(CleaningArea).where(
        CleaningArea.office_id == office.id, CleaningArea.organization_id == office.organization_id,
        CleaningArea.status == "active",
    ).order_by(CleaningArea.name))).all()
    areas_by_id = {area.id: area for area in areas}
    rows = (await db.execute(select(CleaningAreaAssignment, RosterAssignment, Employee.full_name)
        .join(RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id)
        .join(Employee, Employee.id == RosterAssignment.employee_id)
        .where(CleaningAreaAssignment.cleaning_area_id.in_(areas_by_id),
               CleaningAreaAssignment.office_id == office.id,
               CleaningAreaAssignment.status == "active", Employee.organization_id == office.organization_id,
               True if matrix._admin_scope(ctx) else RosterAssignment.employee_id.in_(employees),
               RosterAssignment.duty_date == duty_date, RosterAssignment.service_line == "cleaning",
               RosterAssignment.status.in_(service.ASSIGNMENT_STATUSES | {"missed"}))
        .order_by(CleaningAreaAssignment.sequence, CleaningAreaAssignment.planned_start, CleaningAreaAssignment.id))).all()
    ranked = select(
        CleaningActivity.id,
        func.row_number().over(
            partition_by=CleaningActivity.area_assignment_id,
            order_by=(CleaningActivity.created_at.desc(), CleaningActivity.id.desc()),
        ).label("position"),
    ).where(
        CleaningActivity.area_assignment_id.in_([assignment.id for assignment, _, _ in rows]),
        CleaningActivity.activity_type == "checklist",
    ).subquery()
    latest = {
        activity.area_assignment_id: activity
        for activity in await db.scalars(select(CleaningActivity)
            .join(ranked, ranked.c.id == CleaningActivity.id).where(ranked.c.position == 1))
    }
    reviews = {}
    for review in await db.scalars(select(CleaningActivity).where(
        CleaningActivity.area_assignment_id.in_(latest),
        CleaningActivity.activity_type == "inspection",
    ).order_by(CleaningActivity.created_at.desc(), CleaningActivity.id.desc())):
        reviews.setdefault(review.area_assignment_id, []).append(review)
    details = await service.package_details(db, [(assignment, areas_by_id[assignment.cleaning_area_id]) for assignment, _, _ in rows])
    assignments = []
    for assignment, roster, employee_name in rows:
        area = areas_by_id[assignment.cleaning_area_id]
        if area.is_priority and office.cleaning_priority_hr_review:
            details[assignment.id]["inspection_required"] = True
        required = {item["code"] for item in assignment.checklist_snapshot if item.get("required", True)}
        activity = latest.get(assignment.id)
        completed = required.intersection(activity.payload.get("completed_item_codes", [])) if activity else set()
        decision = latest_decision(reviews.get(assignment.id, []), activity)
        status = "not_started"
        if activity:
            status = "completed" if required == completed else "in_progress"
        template = roster.shift_id
        if not template:
            for sid in cells.get((roster.employee_id, duty_date), ()):
                if sid in shifts:
                    first, last = matrix._window(duty_date, shifts[sid], tz)
                    if first <= roster.planned_start and roster.planned_end <= last:
                        template = sid
                        break
        assignments.append(ShiftBoardAssignment(
            id=assignment.id, rubric=assignment.rubric, run_group=assignment.run_group, occurrence=assignment.occurrence, area_id=area.id, employee_id=roster.employee_id, **details[assignment.id],
            employee_name=employee_name, shift_id=template,
            planned_start=assignment.planned_start, planned_end=assignment.planned_end,
            work_status=status, completed_required=len(completed), required=len(required),
            on_leave=(roster.employee_id, duty_date) in leave or roster.status == "missed",
            sequence=assignment.sequence, roster_assignment_id=roster.id,
            replaced_at=assignment.replaced_at, replaces_assignment_id=assignment.replaces_assignment_id,
            checklist_activity_id=activity.id if activity else None,
            checklist_items=assignment.checklist_snapshot,
            completed_item_codes=activity.payload.get("completed_item_codes", []) if activity else [],
            submitted_note=(activity.payload.get("damaged_qr") or activity.payload.get("note")) if activity else None,
            inspection_status=inspection_status(decision, status == "completed"),
            inspection_notes=decision.payload.get("notes") if decision else None,
            rework_item_codes=decision.payload.get("rework_item_codes", []) if decision else [],
        ))
    pending = []
    occupied = {(str(task.area_id), str(task.shift_id)) for task in assignments if task.replaced_at is None}
    active_ids = {str(area_id) for area_id in areas_by_id}
    plans = await db.scalars(select(CleaningWeekPatternRun.result)
        .join(CleaningWeekPattern, CleaningWeekPattern.id == CleaningWeekPatternRun.pattern_id).where(
        CleaningWeekPattern.office_id == office.id, CleaningWeekPattern.organization_id == office.organization_id,
        CleaningWeekPatternRun.week_start == _monday(duty_date),
        True if matrix._admin_scope(ctx) else CleaningWeekPattern.created_by == ctx.user.id,
    ).order_by(CleaningWeekPattern.created_at.desc()))
    for plan in plans:
        for item in (plan or {}).get("rows", ()):
            key = (item.get("area_id"), item.get("shift_id"))
            if (item.get("duty_date") == duty_date.isoformat() and item.get("status") == "pending"
                    and key[0] in active_ids and key not in occupied):
                pending.append({"area_id": key[0], "shift_id": key[1], "reason": item.get("reason")})
                occupied.add(key)
    return CleaningShiftBoard(timezone=tz.key, published=published, areas=areas, workers=workers, assignments=assignments,
                              floors=portfolio.floor_progress(areas, assignments, list(shifts)), pending_packages=pending)


async def _prepare_roster(
    db: AsyncSession, ctx: TenantContext, payload: PublishedAreaAssignmentCreate, request: Request,
    *, require_new: bool = False, roster_only: bool = False,
):
    ctx.assert_read_only()
    area = await db.get(CleaningArea, payload.cleaning_area_id)
    if area is None or area.status != "active":
        raise NotFoundError("Area aktif tidak ditemukan.")
    if area.is_floor:
        raise ValidationError("Pilih area di lantai ini.")
    office = await _office(db, ctx, area.office_id)
    # Same office lock order as the daily assignment-change flow, followed by
    # the published-week lock shared with matrix publication.
    await db.execute(select(Office.id).where(Office.id == office.id).with_for_update())
    from app.cleaning import standards
    await standards.activate_due(db, office)
    await db.refresh(area)
    if area.status != "active":
        raise NotFoundError("Area aktif tidak ditemukan.")
    week = await db.scalar(matrix._week_query(office, _monday(payload.duty_date)).with_for_update())
    scope = matrix._employee_scope(ctx, office, service_line="cleaning")
    employee = await db.scalar(scope.where(Employee.id == payload.employee_id))
    if employee is None:
        raise NotFoundError("Petugas tidak ditemukan dalam cakupan tim.")
    if week is None or week.status != "published":
        raise ConflictError("Terbitkan jadwal lokasi untuk tanggal ini terlebih dahulu.")
    cells = await matrix._saved_cells(db, office, scope.where(Employee.id == employee.id).subquery(), payload.duty_date, payload.duty_date)
    if payload.shift_id not in cells.get((employee.id, payload.duty_date), ()):
        raise ConflictError("Shift petugas berubah. Perbarui tampilan sebelum menugaskan.")
    shift = await db.get(Shift, payload.shift_id)
    if shift is None or shift.office_id != office.id or shift.status != "active" or shift.organization_id != office.organization_id:
        raise ConflictError("Template shift tidak ditemukan.")
    if await matrix._leave_days(db, scope.where(Employee.id == employee.id).subquery(), payload.duty_date, payload.duty_date):
        raise ConflictError("Petugas sedang cuti pada tanggal tugas.")
    shift_start, shift_end = matrix._window(payload.duty_date, shift, _timezone(office))
    start = payload.planned_start or shift_start
    end = payload.planned_end or shift_end
    if start < shift_start or end > shift_end:
        raise ValidationError("Jam penugasan harus berada dalam shift terbit.")
    overlaps = (await db.scalars(select(RosterAssignment).where(
        RosterAssignment.employee_id == employee.id,
        RosterAssignment.organization_id == office.organization_id,
        RosterAssignment.status.in_(service.ASSIGNMENT_STATUSES),
        RosterAssignment.planned_start < shift_end, RosterAssignment.planned_end > shift_start,
    ).with_for_update())).all()
    matches = [duty for duty in overlaps if duty.office_id == office.id and duty.service_line == "cleaning"
               and duty.duty_date == payload.duty_date and duty.shift_id in (None, shift.id)
               and duty.planned_start <= start and duty.planned_end >= end]
    if len(matches) > 1 or len(overlaps) != len(matches):
        raise ConflictError("Roster petugas bertumpuk atau berbeda dari shift. Periksa roster sebelum menugaskan.")
    if matches:
        roster = matches[0]
        existing = await db.scalar(select(CleaningAreaAssignment).where(
            CleaningAreaAssignment.roster_assignment_id == roster.id,
            CleaningAreaAssignment.cleaning_area_id == area.id,
            CleaningAreaAssignment.occurrence == 0,
        ))
        if existing and not roster_only:
            if (not require_new and existing.status == "active" and existing.replaced_at is None
                and existing.planned_start == start and existing.planned_end == end):
                return area, office, employee, roster, start, end, existing
            raise ConflictError("Area sudah memiliki penugasan untuk petugas ini.")
        if roster.status not in service.SCHEDULABLE_STATUSES:
            raise ConflictError("Roster petugas sudah selesai.")
        if roster.shift_id is None and (area.parent_area_id or area.workers_required > 1 or payload.coworker_ids or roster_only):
            roster.shift_id = shift.id
    else:
        code = "CLEANING-SHIFT"
        await db.execute(insert(RosterPost).values(
            organization_id=office.organization_id, office_id=office.id, code=code,
            name="Shift Kebersihan", service_line="cleaning", status="active",
        ).on_conflict_do_nothing(index_elements=["office_id", "code"]))
        post = await db.scalar(select(RosterPost).where(RosterPost.office_id == office.id, RosterPost.code == code))
        if post.service_line != "cleaning" or post.status != "active":
            raise ConflictError("Pos Shift Kebersihan di lokasi ini perlu diperiksa.")
        from app.site_clients.lifecycle import duty_allowed
        await duty_allowed(db, office, "cleaning", payload.duty_date)
        roster = RosterAssignment(
            organization_id=office.organization_id, office_id=office.id, post_id=post.id,
            employee_id=employee.id, shift_id=shift.id, service_line="cleaning",
            duty_date=payload.duty_date, planned_start=shift_start, planned_end=shift_end,
            source="published_shift", created_by=ctx.user.id,
        )
        db.add(roster)
        await db.flush()
        await log_audit(db, ctx, action="roster.assignment_created", resource_type="roster_assignment",
                        resource_id=roster.id, organization_id=office.organization_id,
                        after={"source": "published_shift", "employee_id": str(employee.id)}, request=request)
    from app.services.qualifications import require_for_duty
    await require_for_duty(db, office.organization_id, employee.id, "cleaning", office.id, roster.post_id, payload.duty_date)
    return area, office, employee, roster, start, end, None


async def _member_conflicts(db, roster, start, end, *, exclude=None):
    conflict = await db.scalar(select(CleaningAreaAssignment.id).where(
        CleaningAreaAssignment.organization_id == roster.organization_id,
        CleaningAreaAssignment.status == "active", CleaningAreaAssignment.replaced_at.is_(None),
        CleaningAreaAssignment.planned_start < end, CleaningAreaAssignment.planned_end > start,
        CleaningAreaAssignment.id != exclude if exclude else True,
        or_(CleaningAreaAssignment.roster_assignment_id == roster.id,
            service.package_member_filter(roster.employee_id)),
    ).limit(1))
    if conflict:
        raise ConflictError("Jam bertumpuk dengan area lain milik petugas.")


def _validate_workers(lead, coworkers):
    ids = [lead, *coworkers]
    if len(ids) != len(set(ids)):
        raise ValidationError("Petugas dalam satu area harus berbeda.")
    return ids


async def assign_from_shift(db, ctx, payload, request, *, require_new=False):
    worker_ids = _validate_workers(payload.employee_id, payload.coworker_ids)
    area, office, employee, roster, start, end, existing = await _prepare_roster(
        db, ctx, payload, request, require_new=require_new,
    )
    package = bool(area.parent_area_id or area.workers_required > 1 or payload.coworker_ids)
    if existing:
        if package:
            linked = (await db.scalars(service.package_rosters(existing.id))).all()
            people = (await db.scalars(select(RosterAssignment.employee_id).where(RosterAssignment.id.in_(linked)))).all()
            if set(people) != set(worker_ids):
                raise ConflictError("Area sudah dibuat. Gunakan Kelola petugas untuk mengubah anggota.")
        return existing
    if package:
        other = await db.scalar(select(CleaningAreaAssignment.id).join(
            RosterAssignment, RosterAssignment.id == CleaningAreaAssignment.roster_assignment_id,
        ).where(CleaningAreaAssignment.cleaning_area_id == area.id,
                CleaningAreaAssignment.status == "active", CleaningAreaAssignment.replaced_at.is_(None),
                RosterAssignment.duty_date == payload.duty_date, RosterAssignment.shift_id == payload.shift_id).limit(1))
        if other:
            raise ConflictError("Area sudah ditugaskan pada shift ini.")
    rosters = [roster]
    for worker_id in payload.coworker_ids:
        _, _, _, member, _, _, _ = await _prepare_roster(db, ctx, payload.model_copy(
            update={"employee_id": worker_id, "coworker_ids": []}), request, roster_only=True)
        rosters.append(member)
    for member in rosters:
        if package:
            await _member_conflicts(db, member, start, end)
        else:
            existing_package = await db.scalar(select(CleaningPackageMember.assignment_id)
                .join(CleaningAreaAssignment, CleaningAreaAssignment.id == CleaningPackageMember.assignment_id)
                .where(CleaningPackageMember.roster_id == member.id, CleaningAreaAssignment.status == "active",
                       CleaningAreaAssignment.planned_start < end, CleaningAreaAssignment.planned_end > start).limit(1))
            if existing_package:
                raise ConflictError("Jam bertumpuk dengan tugas lain.")
    assignment = await db.scalar(insert(CleaningAreaAssignment).values(
        organization_id=office.organization_id, office_id=office.id, roster_assignment_id=roster.id,
        cleaning_area_id=area.id, planned_start=start, planned_end=end, created_by=ctx.user.id,
        checklist_snapshot=area.checklist_items, checklist_version=area.checklist_version,
        standard_rollout_id=area.standard_rollout_id,
        workers_required=area.workers_required, inspection_required=area.inspection_required,
        supervisor_employee_id=ctx.employee_id if employee.manager_id == ctx.employee_id else None,
    ).on_conflict_do_nothing(index_elements=["roster_assignment_id", "cleaning_area_id", "occurrence"]).returning(CleaningAreaAssignment))
    if assignment is None:
        raise ConflictError("Penugasan baru saja dibuat. Perbarui tampilan.")
    if package:
        db.add_all([CleaningPackageMember(assignment_id=assignment.id, roster_id=member.id) for member in rosters])
        await db.flush()
    await log_audit(db, ctx, action="cleaning.area_assignment_created", resource_type="cleaning_area_assignment",
                    resource_id=assignment.id, organization_id=office.organization_id,
                    after={"office_id": str(office.id), "area_id": str(area.id), "roster_assignment_id": str(roster.id),
                           "employee_ids": [str(member.employee_id) for member in rosters]},
                    request=request)
    return assignment

 
async def change_package_members(db, ctx, assignment_id, payload: ChangePackageMembers, request):
    ctx.assert_read_only()
    ids = _validate_workers(payload.lead_employee_id, payload.coworker_ids)
    original, area, anchor, _, _, _ = await service._load_area_assignment(db, assignment_id)
    office = await _office(db, ctx, original.office_id)
    await db.scalar(select(Office.id).where(Office.id == office.id).with_for_update())
    await db.refresh(original, with_for_update=True)
    anchor = await db.get(RosterAssignment, original.roster_assignment_id)
    linked = (await db.scalars(service.package_rosters(original.id))).all()
    if not anchor.shift_id or original.replaced_at or original.status != "active":
        raise ValidationError("Penugasan ini tidak mendukung perubahan petugas.")
    if not linked:
        if not payload.coworker_ids or payload.lead_employee_id != anchor.employee_id:
            raise ValidationError("Pertahankan petugas awal saat menambahkan rekan kerja.")
        linked = [anchor.id]
    before = set((await db.scalars(select(RosterAssignment.employee_id).where(RosterAssignment.id.in_(linked)))).all())
    if before != set(payload.expected_employee_ids):
        raise ConflictError("Daftar petugas berubah. Muat ulang daftar tugas.")
    if not matrix._admin_scope(ctx):
        allowed = set((await db.scalars(matrix._employee_scope(ctx, office, service_line="cleaning").with_only_columns(Employee.id))).all())
        if not before <= allowed:
            raise ForbiddenError("Area berada di luar cakupan tim.")
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise ValidationError("Isi alasan perubahan.")
    members = []
    for person in ids:
        work = PublishedAreaAssignmentCreate(
            cleaning_area_id=area.id, employee_id=person, shift_id=anchor.shift_id, duty_date=anchor.duty_date,
            planned_start=original.planned_start, planned_end=original.planned_end,
        )
        _, _, _, roster, start, end, _ = await _prepare_roster(db, ctx, work, request, roster_only=True)
        await _member_conflicts(db, roster, start, end, exclude=original.id)
        members.append(roster)
    occupied = await db.scalar(select(CleaningAreaAssignment.id).where(
        CleaningAreaAssignment.roster_assignment_id == members[0].id,
        CleaningAreaAssignment.cleaning_area_id == area.id, CleaningAreaAssignment.id != original.id,
    ).limit(1))
    if occupied:
        raise ConflictError("Penanggung jawab sudah memiliki riwayat penugasan area ini pada roster tersebut.")
    await db.execute(delete(CleaningPackageMember).where(CleaningPackageMember.assignment_id == original.id))
    original.roster_assignment_id = members[0].id
    db.add_all([CleaningPackageMember(assignment_id=original.id, roster_id=roster.id) for roster in members])
    await log_audit(db, ctx, action="cleaning.package_members_changed", resource_type="cleaning_area_assignment",
                    organization_id=office.organization_id, resource_id=original.id, request=request,
                    before={"employee_ids": sorted(map(str, before)), "lead_employee_id": str(anchor.employee_id)},
                    after={"employee_ids": list(map(str, ids)), "lead_employee_id": str(ids[0]), "reason": reason})
    await db.flush()
    return original


async def change_assignment(db, ctx, assignment_id: UUID, payload: ChangeCleaningAssignment, request):
    ctx.assert_read_only()
    if payload.employee_id is not None and await db.scalar(service.package_rosters(assignment_id).limit(1)):
        raise ValidationError("Untuk tugas bersama, gunakan Kelola petugas.")

    old = await db.get(CleaningAreaAssignment, assignment_id)
    if old is None:
        raise NotFoundError("Penugasan area tidak ditemukan.")
    office = await _office(db, ctx, old.office_id)
    await db.execute(select(Office.id).where(Office.id == office.id).with_for_update())
    await db.refresh(old, with_for_update=True)
    roster = await db.get(RosterAssignment, old.roster_assignment_id)
    scope = matrix._employee_scope(ctx, office, service_line="cleaning")
    authorized = await db.scalar(scope.where(Employee.id == roster.employee_id)) if roster else None
    if authorized is None or old.organization_id != office.organization_id:
        raise NotFoundError("Penugasan tidak ditemukan dalam cakupan tim.")
    reason = payload.reason.strip()
    if len(reason) < 3:
        raise ValidationError("Isi alasan perubahan.")
    if (old.replaced_at or old.status != "active" or old.sequence != payload.expected_sequence
        or old.roster_assignment_id != payload.expected_roster_assignment_id):
        raise ConflictError("Penugasan sudah berubah. Muat ulang sebelum menyimpan.")
    before = {"employee_id": str(roster.employee_id), "sequence": old.sequence}
    if payload.employee_id and payload.employee_id != roster.employee_id:
        if not payload.shift_id:
            raise ValidationError("Pilih pengganti dari shift terbit.")
        replacement = await assign_from_shift(db, ctx, PublishedAreaAssignmentCreate(
            cleaning_area_id=old.cleaning_area_id, employee_id=payload.employee_id,
            shift_id=payload.shift_id, duty_date=roster.duty_date,
            planned_start=old.planned_start, planned_end=old.planned_end,
        ), request, require_new=True)
        replacement.checklist_snapshot = old.checklist_snapshot
        replacement.checklist_version = old.checklist_version
        replacement.standard_rollout_id = old.standard_rollout_id
        replacement.instruction_override = old.instruction_override
        replacement.replaces_assignment_id = old.id
        old.replaced_at = datetime.now(UTC)
        action = "cleaning.area_assignment_replaced"
    else:
        replacement = old
        action = "cleaning.area_assignment_reordered"
    replacement.sequence = payload.sequence
    await log_audit(db, ctx, action=action, resource_type="cleaning_area_assignment", resource_id=old.id,
                    organization_id=office.organization_id, before=before,
                    after={"assignment_id": str(replacement.id), "sequence": replacement.sequence,
                           "employee_id": str(payload.employee_id or roster.employee_id), "reason": reason},
                    request=request)
    return replacement


async def copy_assignments(db, ctx, payload: CopyCleaningAssignments, request):
    ctx.assert_read_only()
    office = await _office(db, ctx, payload.office_id)
    if not payload.preview:
        await db.execute(select(Office.id).where(Office.id == office.id).with_for_update())
    source = await board(db, ctx, office.id, payload.source_date)
    target = await board(db, ctx, office.id, payload.target_date)
    if not source.published or not target.published:
        raise ConflictError("Terbitkan kedua jadwal sebelum menyalin penugasan.")
    source_workers = {worker.id: worker for worker in source.workers if worker.shift_id == payload.shift_id}
    target_workers = {worker.id: worker for worker in target.workers if worker.shift_id == payload.shift_id and not worker.on_leave}
    occupied_areas = {row.area_id for row in target.assignments if row.shift_id == payload.shift_id and not row.replaced_at}
    occupied_pairs = {(row.area_id, row.employee_id) for row in target.assignments if row.shift_id == payload.shift_id}
    plan = []
    skipped = 0
    for row in source.assignments:
        if row.shift_id != payload.shift_id or row.replaced_at:
            continue
        origin = source_workers.get(row.employee_id)
        destination = target_workers.get(row.employee_id)
        coworkers = [member.employee_id for member in row.members if not member.is_lead]
        if not origin or not destination or any(person not in target_workers for person in coworkers) or row.area_id in occupied_areas or (row.area_id, row.employee_id) in occupied_pairs:
            skipped += 1
            continue
        start = destination.planned_start + (row.planned_start - origin.planned_start)
        end = destination.planned_start + (row.planned_end - origin.planned_start)
        if start < destination.planned_start or end > destination.planned_end:
            skipped += 1
            continue
        entry = PublishedAreaAssignmentCreate(
            cleaning_area_id=row.area_id, employee_id=row.employee_id, coworker_ids=coworkers, shift_id=payload.shift_id,
            duty_date=payload.target_date, planned_start=start, planned_end=end,
        )
        plan.append((entry, row.sequence))
        occupied_pairs.add((row.area_id, row.employee_id))
    token = sha256("\n".join(sorted(f"{entry.model_dump_json()}:{order}" for entry, order in plan)).encode()).hexdigest()
    if payload.preview:
        areas = {area.id: area.name for area in target.areas}
        return {"plan": token, "count": len(plan), "skipped": skipped, "items": [
            {"area": areas[entry.cleaning_area_id], "employee": target_workers[entry.employee_id].name,
             "planned_start": entry.planned_start, "planned_end": entry.planned_end}
            for entry, _ in plan
        ]}
    if token != payload.expected_plan:
        raise ConflictError("Rencana salin berubah. Tinjau pratinjau terbaru.")
    copied = 0
    for entry, sequence in plan:
        try:
            async with db.begin_nested():
                assignment = await assign_from_shift(db, ctx, entry, request, require_new=True)
                assignment.sequence = sequence
        except AppError as error:
            if error.status_code not in (404, 409, 422):
                raise
            skipped += 1
        else:
            copied += 1
    return {"count": copied, "skipped": skipped}
