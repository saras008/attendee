"""Weekly Cleaning patterns evaluated against published shifts."""

import hashlib
import json
from collections import defaultdict
from datetime import timedelta

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.cleaning import service, shift_board
from app.cleaning.planning_schemas import WeekRule
from app.cleaning.schemas import PublishedAreaAssignmentCreate
from app.core.exceptions import AppError, ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import CleaningArea, CleaningAreaAssignment, CleaningPackageMember, CleaningWeekPattern, CleaningWeekPatternRun, Employee, Office, RosterAssignment, Shift
from app.schedules.services import shift_matrix_service as matrix
from app.schedules.services.team_workflow import _timezone
from app.services.audit_service import log_audit


def describe(pattern):
    return dict(id=pattern.id, office_id=pattern.office_id, name=pattern.name, version=pattern.version,
                rules=pattern.items, last_run=pattern.last_run)


async def _pattern(db, ctx, id_, *, lock=False):
    pattern = await db.get(CleaningWeekPattern, id_)
    if not pattern:
        raise NotFoundError("Pola mingguan tidak ditemukan.")
    await shift_board._office(db, ctx, pattern.office_id)
    if not matrix._admin_scope(ctx) and pattern.created_by != ctx.user.id:
        raise ForbiddenError("Pola berada di luar cakupan Anda.")
    if lock:
        await db.refresh(pattern, with_for_update=True)
    return pattern


async def options(db, ctx, office_id):
    office = await shift_board._office(db, ctx, office_id)
    areas = list(await db.scalars(select(CleaningArea).where(
        CleaningArea.office_id == office.id, CleaningArea.organization_id == office.organization_id,
        CleaningArea.status == "active", CleaningArea.is_floor.is_(False),
    ).order_by(CleaningArea.name)))
    shifts = list(await db.scalars(select(Shift).where(
        Shift.organization_id == office.organization_id, Shift.office_id == office.id, Shift.status == "active",
    ).order_by(Shift.name)))
    employees = matrix._employee_scope(ctx, office, service_line="cleaning").with_only_columns(Employee.id, Employee.manager_id).subquery()
    manager_ids = select(employees.c.manager_id).where(employees.c.manager_id.is_not(None))
    managers = list(await db.scalars(select(Employee).where(
        Employee.id.in_(manager_ids), Employee.organization_id == office.organization_id,
        Employee.status == "active", Employee.deleted_at.is_(None),
    ).order_by(Employee.full_name))) if matrix._admin_scope(ctx) else []
    stmt = select(CleaningWeekPattern).where(CleaningWeekPattern.office_id == office.id)
    if not matrix._admin_scope(ctx):
        stmt = stmt.where(CleaningWeekPattern.created_by == ctx.user.id)
    patterns = await db.scalars(stmt.order_by(CleaningWeekPattern.name, CleaningWeekPattern.id))
    return dict(
        timezone=_timezone(office).key,
        areas=[dict(id=row.id, name=row.name, workers_required=row.workers_required) for row in areas],
        shifts=[dict(id=row.id, name=row.name) for row in shifts],
        teams=[dict(id=row.id, name=row.full_name) for row in managers],
        patterns=[describe(row) for row in patterns],
    )


async def save(db, ctx, office_id, payload, request, pattern_id=None):
    ctx.assert_read_only()
    office = await shift_board._office(db, ctx, office_id)
    config = await options(db, ctx, office.id)
    area_ids = {row["id"] for row in config["areas"]}
    shift_ids = {row["id"] for row in config["shifts"]}
    teams = {row["id"] for row in config["teams"]}
    for rule in payload.rules:
        if rule.area_id not in area_ids or rule.shift_id not in shift_ids:
            raise ValidationError("Paket dan shift harus aktif pada organisasi dan site pilihan.")
        if rule.supervisor_id and rule.supervisor_id not in teams:
            raise ValidationError("Tim yang dipilih tidak tersedia pada site ini.")
    items = [rule.model_dump(mode="json") for rule in payload.rules]
    if pattern_id:
        pattern = await _pattern(db, ctx, pattern_id, lock=True)
        if pattern.office_id != office.id:
            raise NotFoundError("Pola mingguan tidak ditemukan pada site ini.")
        if payload.expected_version != pattern.version:
            raise ConflictError("Pola sudah diubah. Muat ulang editor.")
        pattern.version += 1
        pattern.name, pattern.items, pattern.last_run = payload.name, items, None
    else:
        pattern = CleaningWeekPattern(organization_id=office.organization_id, office_id=office.id,
                                      name=payload.name, items=items, created_by=ctx.user.id)
        db.add(pattern)
    await db.flush()
    await log_audit(db, ctx, action="cleaning.week_pattern_saved", resource_type="cleaning_week_pattern",
                    resource_id=pattern.id, organization_id=office.organization_id, request=request,
                    after={"version": pattern.version, "rules": items})
    return describe(pattern)


async def _daily_existing(db, office, day):
    anchor = aliased(RosterAssignment)
    coworker = aliased(RosterAssignment)
    rows = (await db.execute(select(
        CleaningAreaAssignment.cleaning_area_id, anchor.shift_id, anchor.employee_id,
        CleaningAreaAssignment.planned_start, CleaningAreaAssignment.planned_end, coworker.employee_id,
    ).join(anchor, anchor.id == CleaningAreaAssignment.roster_assignment_id)
      .outerjoin(CleaningPackageMember, CleaningPackageMember.assignment_id == CleaningAreaAssignment.id)
      .outerjoin(coworker, coworker.id == CleaningPackageMember.roster_id)
      .where(CleaningAreaAssignment.office_id == office.id, CleaningAreaAssignment.organization_id == office.organization_id,
             CleaningAreaAssignment.status == "active", CleaningAreaAssignment.replaced_at.is_(None),
             anchor.duty_date.between(day - timedelta(days=1), day + timedelta(days=1)))
      .add_columns(anchor.duty_date))).all()
    occupied, busy = set(), defaultdict(set)
    for area, shift, lead, start, end, member, duty_date in rows:
        if duty_date == day:
            occupied.add((area, shift))
        busy[member or lead].add((start, end))
    return occupied, busy


async def _preview(db, ctx, office, pattern, week_start):
    rules = [WeekRule.model_validate(row) for row in pattern.items]
    by_day = defaultdict(list)
    for rule in rules:
        by_day[rule.weekday].append(rule)
    scope = matrix._employee_scope(ctx, office, service_line="cleaning").with_only_columns(Employee.id, Employee.manager_id).subquery()
    managers = dict((await db.execute(select(scope.c.id, scope.c.manager_id))).all())
    result = []
    for weekdays, daily_rules in sorted(by_day.items()):
        day = week_start + timedelta(days=weekdays)
        board = await shift_board.board(db, ctx, office.id, day)
        areas = {area.id: area for area in board.areas if not area.is_floor}
        occupied, busy = await _daily_existing(db, office, day)
        rules_ordered = sorted(daily_rules, key=lambda row: (row.start_offset_minutes, str(row.area_id), str(row.shift_id)))
        for rule in rules_ordered:
            area = areas.get(rule.area_id)
            row = dict(area_id=rule.area_id, area_name=area.name if area else "Paket tidak aktif",
                       shift_id=rule.shift_id, duty_date=day, status="pending", reason=None, workers=[])
            result.append(row)
            if (rule.area_id, rule.shift_id) in occupied or (rule.area_id, None) in occupied:
                row.update(status="skip", reason="Penugasan harian sudah ada.")
                continue
            if not area or not board.published:
                row["reason"] = "Terbitkan roster terlebih dahulu." if area else "Paket sudah tidak aktif."
                continue
            candidates = [worker for worker in board.workers if worker.shift_id == rule.shift_id and not worker.on_leave
                          and (not rule.supervisor_id or managers.get(worker.id) == rule.supervisor_id)]
            if not candidates:
                row["reason"] = "Tidak ada petugas tersedia pada tim dan shift ini."
                continue
            start = candidates[0].planned_start + timedelta(minutes=rule.start_offset_minutes)
            end = start + timedelta(minutes=rule.duration_minutes) if rule.duration_minutes else candidates[0].planned_end
            row.update(planned_start=start, planned_end=end)
            if end <= start or end > candidates[0].planned_end:
                row["reason"] = "Rentang waktu melampaui jam shift."
                continue
            available = sorted((worker for worker in candidates if not any(
                start < busy_end and end > busy_start for busy_start, busy_end in busy[worker.id]
            )), key=lambda worker: (len(busy[worker.id]), worker.name, str(worker.id)))
            selected = available[:area.workers_required]
            if len(selected) < area.workers_required:
                row["reason"] = f"Butuh {area.workers_required} petugas, tersedia {len(selected)}."
                continue
            row.update(status="ready", workers=[dict(id=worker.id, name=worker.name) for worker in selected])
            for worker in selected:
                busy[worker.id].add((start, end))
    token = hashlib.sha256(json.dumps([pattern.version, week_start, result], default=str, sort_keys=True).encode()).hexdigest()
    return dict(week_start=week_start, preview_token=token, rows=result)


async def run(db, ctx, pattern_id, payload, request):
    ctx.assert_read_only()
    pattern = await _pattern(db, ctx, pattern_id, lock=bool(payload.preview_token))
    office = await shift_board._office(db, ctx, pattern.office_id)
    existing_run = None
    if payload.preview_token:
        await db.execute(select(Office.id).where(Office.id == office.id).with_for_update())
        existing_run = await db.get(CleaningWeekPatternRun, (pattern.id, payload.week_start))
        if existing_run and existing_run.result["preview_token"] == payload.preview_token:
            return existing_run.result
    from app.cleaning import standards
    await standards.activate_due(db, office)
    preview = await _preview(db, ctx, office, pattern, payload.week_start)
    if not payload.preview_token:
        return preview
    if preview["preview_token"] != payload.preview_token:
        raise ConflictError("Roster atau penugasan berubah. Tinjau pratinjau terbaru.")
    for row in preview["rows"]:
        if row["status"] != "ready":
            continue
        workers = row["workers"]
        try:
            async with db.begin_nested():
                created = await shift_board.assign_from_shift(db, ctx, PublishedAreaAssignmentCreate(
                    cleaning_area_id=row["area_id"], employee_id=workers[0]["id"],
                    coworker_ids=[worker["id"] for worker in workers[1:]], shift_id=row["shift_id"],
                    duty_date=row["duty_date"], planned_start=row["planned_start"], planned_end=row["planned_end"],
                ), request, require_new=True)
            row.update(status="created", assignment_id=created.id)
        except AppError as exc:
            if exc.status_code not in (404, 409, 422):
                raise
            row.update(status="pending", reason=str(exc.detail))
    result = jsonable_encoder(dict(preview, applied=True))
    pattern.last_run = result
    if existing_run is None:
        db.add(CleaningWeekPatternRun(pattern_id=pattern.id, week_start=payload.week_start, result=result))
    else:
        existing_run.result = result
    await log_audit(db, ctx, action="cleaning.week_pattern_applied", resource_type="cleaning_week_pattern",
                    organization_id=office.organization_id, resource_id=pattern.id, request=request,
                    after={"week_start": str(payload.week_start), "created": sum(
                        row["status"] == "created" for row in result["rows"])})
    return result
