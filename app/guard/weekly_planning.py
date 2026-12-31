"""Plan a week of patrol rounds using published security shifts."""

import hashlib
import json
from collections import Counter
from datetime import date, timedelta
from hmac import compare_digest
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.guard import service
from app.guard.schemas import PatrolRouteAssignmentCreate
from app.models.entities import (
    LeaveAbsence, PatrolRoute, PatrolRouteAssignment, PatrolWeeklyPattern,
    PatrolWeeklyPatternRevision, RosterAssignment, Shift, User,
)
from app.schedules.matrix_schemas import SchedulingPolicy
from app.services.audit_service import log_audit


class RoundRule(BaseModel):
    route_id: UUID
    offset_minutes: int = Field(ge=0, lt=1440)
    duration_minutes: int = Field(gt=0, le=1440)


class PatternEdit(BaseModel):
    rounds: list[RoundRule] = Field(max_length=12)
    effective_from: date | None = None


class WeekRequest(BaseModel):
    office_id: UUID
    week_start: date


class WeekApply(WeekRequest):
    preview_token: str = Field(pattern=r"^[a-f0-9]{64}$")
    workers: dict[str, UUID | None] = Field(min_length=1, max_length=840)


async def _office(db, ctx, office_id):
    if not (ctx.roles & service.COMMAND_ROLES or ctx.is_super_admin):
        raise ForbiddenError("Pengaturan pola patroli memerlukan akses operasional.")
    return await service._get_office(db, ctx, office_id)


async def _lock(db, office_id):
    await db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:scope, 0))"),
                     {"scope": f"weekly-patrol:{office_id}"})


async def get_pattern(db, ctx, office_id, shift_id, as_of=None):
    office = await _office(db, ctx, office_id)
    day = as_of or service._now().astimezone(service._timezone(office)).date()
    patterns = _patterns_on(await _patterns(db, office_id, day, day), day)
    return {"rounds": patterns[shift_id][1] if shift_id in patterns else []}


async def pattern_history(db, ctx, office_id, shift_id):
    await _office(db, ctx, office_id)
    revisions = await db.execute(select(
        PatrolWeeklyPatternRevision,
        User.full_name,
    ).outerjoin(User, User.id == PatrolWeeklyPatternRevision.created_by)
      .where(PatrolWeeklyPatternRevision.office_id == office_id, PatrolWeeklyPatternRevision.shift_id == shift_id)
      .order_by(PatrolWeeklyPatternRevision.effective_from.desc(), PatrolWeeklyPatternRevision.id.desc()).limit(50))
    history = [
        {"id": row.id, "effective_from": row.effective_from, "created_at": row.created_at,
         "round_count": len(row.rounds), "author": author, "rounds": row.rounds}
        for row, author in revisions
    ]
    baseline = await db.get(PatrolWeeklyPattern, (office_id, shift_id))
    if baseline:
        history.append({"id": 0, "effective_from": None, "created_at": None,
                        "round_count": len(baseline.rounds), "author": None, "rounds": baseline.rounds})
    return history


async def save_pattern(db, ctx, office_id, shift_id, payload, request):
    ctx.assert_read_only()
    office = await _office(db, ctx, office_id)
    await _lock(db, office_id)
    shift = await db.get(Shift, shift_id)
    if shift is None or shift.office_id != office.id or shift.status != "active" or shift.organization_id != office.organization_id:
        raise ValidationError("Pilih shift dari organisasi lokasi ini.")

    zone = service._timezone(office)
    today = service._now().astimezone(zone).date()
    effective = payload.effective_from or today
    if effective < today:
        raise ValidationError("Tanggal berlaku harus hari ini atau sesudahnya.")
    patterns = _patterns_on(await _patterns(db, office_id, effective, effective), effective)
    before = patterns.get(shift_id, (None, []))[1]
    if sum(len(rules) for _, rules in patterns.values()) - len(before) + len(payload.rounds) > 120:
        raise ValidationError("Maksimal 120 aturan putaran per lokasi pada satu tanggal.")
    start, end = service._window(effective, shift, zone)
    keys = {(row.route_id, row.offset_minutes, row.duration_minutes) for row in payload.rounds}
    if len(keys) != len(payload.rounds):
        raise ValidationError("Rute dan jam putaran yang sama muncul lebih dari sekali.")
    for row in payload.rounds:
        route = await service._get_route(db, ctx, row.route_id, manage=True)
        if route.office_id != office.id or route.status != "active" or not await service._route_snapshot(db, route):
            raise ValidationError("Pilih rute dengan checkpoint aktif di lokasi ini.")
        if start + timedelta(minutes=row.offset_minutes + row.duration_minutes) > end:
            raise ValidationError("Waktu mulai dan durasi putaran harus berada di dalam shift.")

    rounds = [row.model_dump(mode="json") for row in payload.rounds]
    db.add(PatrolWeeklyPatternRevision(office_id=office_id, shift_id=shift_id, rounds=rounds,
                                       effective_from=effective, created_by=ctx.user.id))
    await log_audit(db, ctx, action="guard.weekly_pattern_saved", resource_type="patrol_weekly_pattern",
                    resource_id=shift_id, organization_id=office.organization_id,
                    before={"office_id": str(office_id), "rounds": before},
                    after={"office_id": str(office_id), "rounds": rounds, "effective_from": str(effective)}, request=request)
    return {"rounds": rounds}


async def _patterns(db, office_id, start, end):
    baseline = await db.scalars(select(PatrolWeeklyPattern).where(PatrolWeeklyPattern.office_id == office_id))
    patterns = [(p.shift_id, date.min, 0, p.rounds) for p in baseline]
    revisions = PatrolWeeklyPatternRevision
    prior = select(
        revisions.id,
        func.row_number().over(
            partition_by=revisions.shift_id, order_by=(revisions.effective_from.desc(), revisions.id.desc()),
        ).label("rank"),
    ).where(revisions.office_id == office_id, revisions.effective_from < start).subquery()
    latest_prior = select(prior.c.id).where(prior.c.rank == 1)
    rows = await db.scalars(select(revisions).where(
        revisions.office_id == office_id,
        revisions.id.in_(latest_prior) | revisions.effective_from.between(start, end),
    ).order_by(revisions.effective_from, revisions.id))
    return patterns + [(p.shift_id, p.effective_from, p.id, p.rounds) for p in rows]


def _patterns_on(patterns, day):
    return {shift_id: (revision_id, rounds) for shift_id, effective, revision_id, rounds in patterns if effective <= day}


async def has_active_patterns(db, office_id, week_start):
    days = [week_start + timedelta(days=index) for index in range(7)]
    patterns = await _patterns(db, office_id, days[0], days[-1])
    return any(rules for day in days for _, rules in _patterns_on(patterns, day).values())


def _token(office_id, week_start, patterns, published_at):
    data = [str(office_id), str(week_start), str(published_at), sorted(
        [(str(shift), str(day), revision) for shift, day, revision, _ in patterns]
    )]
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def _assignment_key(row):
    return row.route_id, row.shift_id, row.planned_start, row.planned_end


async def _candidates(db, office, day, start, end, workers):
    eligible, conflicts = [], set()
    for worker in workers:
        try:
            await service._validate_patrol_worker(db, office, worker.employee_id, day, start, end, lock=False)
        except ConflictError as exc:
            conflicts.add(str(exc.detail))
            continue
        eligible.append({"id": worker.employee_id, "name": worker.full_name})
    return eligible, sorted(conflicts)


async def _post_coverage(db, office, week_start, week_end):
    policy = SchedulingPolicy.model_validate(office.scheduling_policy)
    targets = {}
    for target in policy.staffing_targets:
        if target.service_line == "security" and target.destination_id:
            targets.setdefault(target.shift_id, {})[target.destination_id] = target.minimum_people
    if not targets:
        return targets, [], []
    duties = list(await db.scalars(select(RosterAssignment).where(
        RosterAssignment.organization_id == office.organization_id,
        RosterAssignment.office_id == office.id, RosterAssignment.service_line == "security",
        RosterAssignment.duty_date.between(week_start - timedelta(days=1), week_end + timedelta(days=1)),
        RosterAssignment.post_id.in_({post for posts in targets.values() for post in posts}),
        RosterAssignment.status.not_in(("replaced", "cancelled", "missed")),
    )))
    leave = list(await db.scalars(select(LeaveAbsence).where(
        LeaveAbsence.organization_id == office.organization_id,
        LeaveAbsence.employee_id.in_({duty.employee_id for duty in duties}),
        LeaveAbsence.status == "approved", LeaveAbsence.start_date <= week_end,
        LeaveAbsence.end_date >= week_start - timedelta(days=1),
    )))
    return targets, duties, leave


def _has_post_coverage(targets, duties, leave, workers, start, end):
    roster = {worker.employee_id for worker in workers}
    for post_id, minimum in targets.items():
        coverage = [
            duty for duty in duties if duty.post_id == post_id and duty.employee_id in roster
            and duty.planned_start < end and duty.planned_end > start
            and not any(row.employee_id == duty.employee_id and row.start_date <= duty.duty_date <= row.end_date
                        for row in leave)
        ]
        boundaries = {start, *(duty.planned_end for duty in coverage if duty.planned_end < end)}
        if any(len({duty.employee_id for duty in coverage
                    if duty.planned_start <= boundary < duty.planned_end}) < minimum for boundary in boundaries):
            return False
    return True


async def _preview(db, office, week_start, patterns, week):
    if week_start.weekday() != 0:
        raise ValidationError("Pilih hari Senin sebagai awal minggu.")
    zone = service._timezone(office)
    week_end = week_start + timedelta(days=6)
    assignments = list(await db.scalars(select(PatrolRouteAssignment).where(
        PatrolRouteAssignment.office_id == office.id, PatrolRouteAssignment.organization_id == office.organization_id,
        PatrolRouteAssignment.duty_date.between(week_start, week_end),
    )))
    existing = {_assignment_key(row) for row in assignments}
    load = Counter(row.employee_id for row in assignments if row.employee_id)
    route_ids = {UUID(rule["route_id"]) for _, _, _, rules in patterns for rule in rules}
    routes = {route.id: route for route in await db.scalars(select(PatrolRoute).where(
        PatrolRoute.office_id == office.id, PatrolRoute.organization_id == office.organization_id,
        PatrolRoute.id.in_(route_ids),
    ))}
    ready = {route.id for route in routes.values() if route.status == "active" and await service._route_snapshot(db, route)}
    shifts = {shift.id: shift for shift in await db.scalars(select(Shift).where(
        Shift.id.in_([shift_id for shift_id, _, _, _ in patterns]), Shift.organization_id == office.organization_id, Shift.office_id == office.id,
    ))}
    targets, post_duties, leave = await _post_coverage(db, office, week_start, week_end)
    rows, proposed, days_without_shift = [], {}, []
    for index in range(7):
        day = week_start + timedelta(days=index)
        try:
            schedule = await service._published_shift_options(db, office, day)
        except ValidationError:
            schedule = []
        if not schedule:
            days_without_shift.append(day)
        effective = _patterns_on(patterns, day)
        if sum(len(rules) for _, rules in effective.values()) > 120:
            raise ValidationError("Maksimal 120 aturan putaran per lokasi pada satu tanggal.")
        for shift_id, (revision, rules) in sorted(effective.items()):
            workers = [worker for worker in schedule if worker.shift_id == shift_id]
            if not workers:
                continue
            shift = shifts[shift_id]
            shift_start, shift_end = service._window(day, shift, zone)
            for position, rule in enumerate(PatternEdit(rounds=rules).rounds):
                start = shift_start + timedelta(minutes=rule.offset_minutes)
                end = start + timedelta(minutes=rule.duration_minutes)
                already_exists = (rule.route_id, shift.id, start, end) in existing
                blocked = None
                if rule.route_id not in ready:
                    blocked = "Rute tidak aktif atau checkpoint perlu diperiksa."
                elif revision and start < service._now() and not already_exists:
                    blocked = "Waktu mulai sudah lewat."
                elif end > shift_end:
                    blocked = "Jam putaran sudah berada di luar shift."
                eligible, conflicts = ([], []) if already_exists or blocked else await _candidates(
                    db, office, day, start, end, workers,
                )
                if eligible and shift.id in targets:
                    posts = targets[shift.id]
                    occupied = {duty.employee_id for duty in post_duties if duty.post_id in posts
                                and duty.planned_start < end and duty.planned_end > start}
                    eligible = [worker for worker in eligible if worker["id"] not in occupied]
                    if occupied:
                        conflicts.append("Petugas yang menjaga pos pada jam ini tetap di pos.")
                    if eligible and not _has_post_coverage(posts, post_duties, leave, workers, start, end):
                        eligible = []
                        conflicts.append("Target petugas jaga pos perlu dipenuhi sepanjang putaran.")
                suggested = min((worker["id"] for worker in eligible if not any(
                    prior_start < end and prior_end > start for prior_start, prior_end in proposed.get(worker["id"], [])
                )), key=lambda worker: (load[worker], worker), default=None)
                if suggested:
                    proposed.setdefault(suggested, []).append((start, end))
                    load[suggested] += 1
                elif eligible:
                    conflicts.append("Petugas tersedia sudah diusulkan untuk putaran lain pada jam yang bertumpuk.")
                rows.append({
                    "id": f"{day}:{shift.id}:{position}", "route_id": rule.route_id,
                    "route_name": routes[rule.route_id].name if rule.route_id in routes else "Rute tidak tersedia",
                    "shift_id": shift.id, "shift_name": shift.name, "duty_date": day,
                    "planned_start": start, "planned_end": end, "already_exists": already_exists,
                    "blocked_reason": blocked, "workers": eligible, "employee_id": suggested, "conflicts": conflicts,
                })
    return {"rounds": rows, "days_without_shift": days_without_shift, "timezone": zone.key,
            "draft_published_at": week.patrol_draft_published_at if week else None,
            "preview_token": _token(office.id, week_start, patterns, week.published_at if week else None)}


async def preview_week(db, ctx, payload):
    office = await _office(db, ctx, payload.office_id)
    week = await db.scalar(service._week_query(office, payload.week_start))
    return await _preview(db, office, payload.week_start, await _patterns(db, office.id, payload.week_start, payload.week_start + timedelta(days=6)), week)


async def apply_week(db, ctx, payload, request):
    ctx.assert_read_only()
    office = await _office(db, ctx, payload.office_id)
    await _lock(db, office.id)
    patterns = await _patterns(db, office.id, payload.week_start, payload.week_start + timedelta(days=6))
    ids = {UUID(rule["route_id"]) for _, _, _, rules in patterns for rule in rules}
    await db.execute(select(PatrolRoute.id).where(
        PatrolRoute.id.in_(ids), PatrolRoute.office_id == office.id,
    ).order_by(PatrolRoute.id).with_for_update())
    week = await db.scalar(service._week_query(office, payload.week_start).with_for_update())
    published_at = week.published_at if week else None
    if not compare_digest(_token(office.id, payload.week_start, patterns, published_at), payload.preview_token):
        raise ConflictError("Pola patroli atau roster terbit berubah. Muat ulang pratinjau.")
    preview = await _preview(db, office, payload.week_start, patterns, week)
    rows = {row["id"]: row for row in preview["rounds"]}
    created, skipped = [], []
    for key, worker in payload.workers.items():
        row = rows.get(key)
        if row is None:
            skipped.append({"id": key, "reason": "Shift tidak tersedia. Muat ulang pratinjau."})
            continue
        reason = row["blocked_reason"]
        if row["already_exists"]:
            reason = "Putaran sudah ada."
        elif worker and worker not in {candidate["id"] for candidate in row["workers"]}:
            reason = "Petugas sudah tidak tersedia pada waktu putaran."
        if not reason:
            try:
                async with db.begin_nested():
                    item = await service.create_route_assignment(db, ctx, PatrolRouteAssignmentCreate(
                        route_id=row["route_id"], shift_id=row["shift_id"], duty_date=row["duty_date"],
                        planned_start=row["planned_start"], planned_end=row["planned_end"], employee_id=worker,
                    ), request=request)
                created.append({"id": key, "assignment_id": item.id})
            except (ConflictError, ValidationError) as exc:
                reason = str(exc.detail)
        if reason:
            skipped.append({"id": key, "route_name": row["route_name"], "reason": reason})
    return {"created": created, "skipped": skipped}



async def weekly_summary(db, ctx, payload):
    office = await _office(db, ctx, payload.office_id)
    if payload.week_start.weekday() != 0:
        raise ValidationError("Pilih hari Senin sebagai awal minggu.")
    rounds = await service.list_route_assignments(
        db, ctx, office_id=office.id, duty_date=payload.week_start, date_to=payload.week_start + timedelta(days=6),
    )
    shifts = {shift.id: shift.name for shift in await db.scalars(select(Shift).where(
        Shift.organization_id == office.organization_id, Shift.office_id == office.id,
        Shift.id.in_({row["shift_id"] for row in rounds if row["shift_id"]}),
    ))}
    now = service._now()
    groups = {}
    for row in rounds:
        shift_id = row["shift_id"]
        group = groups.setdefault(shift_id, {
            "shift_id": shift_id, "shift_name": shifts.get(shift_id, "Tanpa shift"),
            "assigned": 0, "vacant": 0, "reassigned": 0, "missed": 0,
        })
        group["assigned" if row["employee_id"] else "vacant"] += 1
        if row["reassignment_history"]:
            group["reassigned"] += 1
        if row["planned_end"] and row["planned_end"] <= now and row["scanned_count"] == 0:
            group["missed"] += 1
    return {"office_name": office.name, "shifts": sorted(groups.values(), key=lambda row: row["shift_name"])}
