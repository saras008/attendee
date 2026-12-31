"""BKO eligibility is re-evaluated against both published and proposed work."""

from collections import defaultdict
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import select

from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import Employee, Office
from app.permissions.context import BUJP_ADMIN, HR_ADMIN, OFFICE_ADMIN, SQUAD_LEADER, SUPERVISOR
from app.schedules.matrix_schemas import SchedulingPolicy
from app.schedules.services import shift_matrix_service as matrix
from app.schedules.services.duty_constraints import Window, load_constraints
from app.services.qualifications import require_for_duty


def _grant(ctx, site, roles):
    return ctx.is_super_admin or any(
        g.name in roles
        and (
            g.office_id == site.id
            or (g.office_id is None and (g.name == HR_ADMIN or site.id in ctx.employee_office_ids))
        )
        and (g.organization_id or ctx.organization_id) == site.organization_id
        for g in ctx.grants
    )


def _scope(office, post, payload, *, duty_start=None):
    if (
        post.office_id != office.id
        or post.organization_id != office.organization_id
        or office.status != "active"
        or post.status != "active"
    ):
        raise ValidationError("Lokasi dan pos harus aktif dan sesuai.")
    if (
        not payload.planned_start.tzinfo
        or not payload.planned_end.tzinfo
        or (duty_start or payload.planned_start).astimezone(local_zone(office.timezone)).date()
        != payload.duty_date
        or not timedelta() < payload.planned_end - payload.planned_start <= timedelta(days=1)
    ):
        raise ValidationError("Periksa tanggal dan jendela tugas lokasi tujuan.")
    return (
        select(Employee, Office)
        .join(Office, Office.id == matrix._primary_office().correlate(Employee))
        .where(
            Employee.organization_id == office.organization_id,
            Office.organization_id == office.organization_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
            Employee.service_line == post.service_line,
            Employee.employment_status == "active",
            Employee.status == "active",
            Employee.deleted_at.is_(None),
            Employee.id != payload.replaces_employee_id,
        )
    )


async def _evaluate(db, office, post, payload, origin, people):
    day = payload.duty_date
    start = day - timedelta(days=day.weekday())
    matrix._require_monday(start)
    end = start + timedelta(days=6)
    scope = select(Employee.id).where(Employee.id.in_(people)).subquery()
    rules = await load_constraints(db, origin, scope, start, end)
    saved = await matrix._saved_cells(
        db, origin, scope, start - timedelta(days=3), end + timedelta(days=3)
    )
    destination = SchedulingPolicy.model_validate(office.scheduling_policy)
    cross = origin.id != office.id
    policies = [rules.policy, destination] if cross else [destination]
    grouped = []
    for cells in [saved, rules.cells]:
        per_person = defaultdict(dict)
        for (person, date), ids in cells.items():
            per_person[person][date] = ids
        grouped.append(per_person)
    for person in people:
        try:
            if (
                person not in rules.people
                or (person, day) in rules.leave
                or (person in rules.transfers and payload.planned_start >= rules.transfers[person])
            ):
                raise ConflictError("Personel tidak tersedia atau penempatan berubah.")
            if cross:
                await require_for_duty(
                    db, office.organization_id, person, post.service_line, office.id, post.id, day
                )
            else:
                rules.require_qualified(person, day, post.id)
            minutes = int((payload.planned_end - payload.planned_start).total_seconds() // 60)
            proposed = Window(
                day,
                office.id,
                payload.planned_start,
                payload.planned_end,
                minutes,
                payload.shift_id,
            )
            workload = overtime = 0
            for mapping in grouped:
                windows = []
                if mapping[person].get(day) == ():
                    raise ConflictError("Jadwal OFF harus direvisi sebelum BKO.")
                for date, ids in mapping[person].items():
                    for sid in ids or ():
                        shift = rules.templates.get(sid)
                        if not shift:
                            raise ConflictError("Template asal tidak tersedia.")
                        first, last = matrix._window(date, shift, local_zone(origin.timezone))
                        windows.append(
                            Window(date, origin.id, first, last, matrix._paid_minutes(shift), sid)
                        )
                for r in rules.rosters.get(person, ()):
                    if r.planned_start < proposed.end and r.planned_end > proposed.start:
                        raise ConflictError("Ada bentrok penugasan.")
                    if not any(
                        w.site == r.office_id
                        and w.start <= r.planned_start
                        and w.end >= r.planned_end
                        for w in windows
                    ):
                        windows.append(
                            Window(
                                r.duty_date,
                                r.office_id,
                                r.planned_start,
                                r.planned_end,
                                int((r.planned_end - r.planned_start).total_seconds() // 60),
                                r.shift_id,
                            )
                        )
                base = sum(w.minutes for w in windows if start <= w.day <= end)
                workload = max(workload, base)
                # A local roster post inside a scheduled shift does not add a second shift.
                covered = any(
                    w.site == office.id
                    and w.start <= proposed.start
                    and w.end >= proposed.end
                    and payload.shift_id in (None, w.template)
                    for w in windows
                )
                if not covered:
                    windows.append(proposed)
                for policy in policies:
                    replace(rules, policy=policy).check_windows(windows, {day})
                for limit in (
                    origin.weekly_scheduled_minutes_limit,
                    office.weekly_scheduled_minutes_limit,
                ):
                    if limit:
                        overtime = max(
                            overtime, min(minutes, base + (0 if covered else minutes) - limit)
                        )
            reserve = person in rules.policy.reserve_employee_ids
            yield (
                person,
                {
                    "origin_id": origin.id,
                    "cross_site": cross,
                    "origin_minutes": workload,
                    "overtime_minutes": overtime,
                    "reserve": reserve,
                    "priority": 5 if overtime else 1 + 2 * int(cross) + int(not reserve),
                },
            )
        except (ConflictError, ValidationError) as exc:
            yield person, exc


async def assess(db, office, post, payload, *, duty_start=None):
    row = (
        await db.execute(
            _scope(office, post, payload, duty_start=duty_start)
            .where(Employee.id == payload.replacement_employee_id)
            .with_for_update(of=Employee)
            .execution_options(populate_existing=True)
        )
    ).first()
    if not row:
        raise ValidationError("Personel aktif dan penempatan yang sesuai diperlukan.")
    person, origin = row
    async for _, result in _evaluate(db, office, post, payload, origin, [person.id]):
        if isinstance(result, Exception):
            raise result
        return result


async def candidates(db, ctx, office, post, payload):
    ctx.assert_read_only()
    admins = {HR_ADMIN, OFFICE_ADMIN, BUJP_ADMIN}
    query = _scope(office, post, payload)
    if not _grant(ctx, office, admins):
        role = {"security": SQUAD_LEADER, "cleaning": SUPERVISOR}.get(post.service_line)
        if not role or not ctx.employee_id or not _grant(ctx, office, {role}):
            raise ForbiddenError("Akses kandidat tidak tersedia.")
        await matrix._office_in_scope(db, ctx, office.id)
        query = query.where(
            Employee.id.in_(select(matrix._employee_scope(ctx, office).subquery().c.id))
        )
    groups = defaultdict(dict)
    for person, origin in await db.execute(query):
        if origin.id == office.id or _grant(ctx, origin, admins):
            groups[origin][person.id] = person.full_name
    result = []
    for origin, people in groups.items():
        async for person, data in _evaluate(db, office, post, payload, origin, list(people)):
            if isinstance(data, dict):
                result.append(
                    dict(
                        employee_id=person,
                        employee_name=people[person],
                        origin_name=origin.name,
                        **data,
                    )
                )
    return sorted(
        result,
        key=lambda r: (r["priority"], r["origin_minutes"], r["employee_name"], r["employee_id"]),
    )
