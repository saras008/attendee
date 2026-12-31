"""Deterministic weekly staffing scenarios. Only in-memory copies are changed."""

from collections import Counter, defaultdict
from dataclasses import replace
from datetime import timedelta

from sqlalchemy import select

from app.core.exceptions import ConflictError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import (
    CleaningArea,
    CleaningAreaAssignment,
    CompanyHoliday,
    Employee,
    RosterPost,
)
from app.schedules.services.duty_constraints import load_constraints
from app.schedules.services.shift_matrix_service import _paid_minutes, _window


async def simulate(db, office, scope, start, targets, preferences, overtime_rate):
    end = start + timedelta(days=6)
    rules = await load_constraints(db, office, scope, start, end)
    org = office.organization_id
    names = dict(
        (
            await db.execute(
                select(Employee.id, Employee.full_name).where(
                    Employee.organization_id == org, Employee.id.in_(rules.people)
                )
            )
        ).all()
    )
    holidays = set(
        await db.scalars(
            select(CompanyHoliday.holiday_date).where(
                CompanyHoliday.organization_id == org,
                CompanyHoliday.status == "active",
                CompanyHoliday.holiday_date.between(start, end),
            )
        )
    )
    week = [start + timedelta(days=i) for i in range(7)]
    days = [day for day in week if day not in holidays]
    destinations = {}
    for line, model in (("security", RosterPost), ("cleaning", CleaningArea)):
        ids = {t.destination_id for t in targets if t.service_line == line and t.destination_id}
        if not ids:
            continue
        query = select(model.id, model.name).where(
            model.id.in_(ids),
            model.organization_id == org,
            model.office_id == office.id,
            model.status == "active",
        )
        if model is RosterPost:
            query = query.where(model.service_line == line)
        for key, name in await db.execute(query):
            destinations[line, key] = name
    for t in targets:
        if t.destination_id and (t.service_line, t.destination_id) not in destinations:
            raise ValidationError("Pos atau area kebutuhan tidak tersedia di lokasi ini.")
        if t.shift_id not in rules.templates or rules.templates[t.shift_id].status != "active":
            raise ValidationError("Template kebutuhan tidak aktif di lokasi ini.")
    duties = defaultdict(list)
    bko = 0
    cleaning = []
    for person, rosters in rules.rosters.items():
        for r in rosters:
            if (
                r.office_id != office.id
                or r.duty_date not in week
                or r.status == "missed"
                or r.service_line != rules.people[person]
            ):
                continue
            duties[person, r.duty_date].append(r)
            bko += int(bool(r.bko_assignment_id or r.source == "bko"))
            if r.service_line == "cleaning":
                cleaning.append(r.id)
    areas = defaultdict(set)
    if cleaning:
        a = CleaningAreaAssignment
        for rid, area in await db.execute(
            select(a.roster_assignment_id, a.cleaning_area_id).where(
                a.organization_id == org,
                a.office_id == office.id,
                a.roster_assignment_id.in_(cleaning),
                a.status == "active",
                a.replaced_at.is_(None),
            )
        ):
            areas[rid].add(area)
    # Post and area minima are included in the overall service target.
    specific = Counter()
    for target in targets:
        if target.destination_id:
            specific[target.service_line, target.shift_id] += target.minimum_people
    residual = []
    for target in targets:
        reserved = specific[target.service_line, target.shift_id]
        if target.destination_id or not reserved:
            residual.append(target)
        elif target.minimum_people > reserved:
            destinations[target.service_line, target.shift_id] = (
                f"{target.service_line} · sisa kebutuhan di luar pos atau area"
            )
            residual.append(
                target.model_copy(update={"minimum_people": target.minimum_people - reserved})
            )
    ordered = sorted(
        residual,
        key=lambda t: (
            rules.templates[t.shift_id].start_time,
            t.destination_id is None,
            t.shift_id,
            str(t.destination_id),
        ),
    )
    return {
        "scenarios": [
            _scenario(
                name,
                rules,
                names,
                week,
                days,
                ordered,
                preferences,
                overtime_rate,
                destinations,
                duties,
                areas,
                bko,
            )
            for name in ("Preferensi", "Pemerataan")
        ]
    }


def _proposal(ids, sid):
    proposed = ids if sid in ids else (*ids, sid)
    if len(proposed) > 8:
        raise ValidationError("Maksimal delapan shift per tanggal tugas.")
    return proposed


def _night(shift):
    return (
        shift.crosses_midnight
        or shift.end_time <= shift.start_time
        or shift.start_time.hour >= 22
        or shift.start_time.hour < 6
    )


def _scenario(
    name, rules, names, week, days, targets, preferences, rate, destinations, duties, areas, bko
):
    zone = local_zone(rules.office.timezone)
    limit = rules.office.weekly_scheduled_minutes_limit
    minutes, nights, weekends = Counter(), Counter(), Counter()

    def count(p, day, shift):
        minutes[p] += _paid_minutes(shift)
        nights[p] += int(_night(shift))
        weekends[p] += int(day.weekday() >= 5)

    # Each validator sees that person's fixed duties and the scenario so far.
    workers = {p: replace(rules, cells={}) for p in names}
    for (p, day), ids in rules.cells.items():
        if p not in workers:
            continue
        workers[p].cells[p, day] = ids
        if day in week and (p, day) not in rules.leave:
            for sid in ids or ():
                if sid in rules.templates:
                    count(p, day, rules.templates[sid])
    rows = []
    conflicts = 0
    used = set()
    alternatives = []
    for day in days:
        for t in targets:
            sid = t.shift_id
            shift = rules.templates[sid]
            begin, finish = _window(day, shift, zone)
            ranked = []
            reasons = set()
            for p, worker in workers.items():
                if rules.people[p] != t.service_line:
                    continue
                key = p, day
                if (p, day, sid) in used:
                    reasons.add("Sudah dialokasikan pada kebutuhan lain.")
                    continue
                fixed = rules.cells.get(key)
                if fixed is not None and sid not in fixed:
                    reasons.add("Jadwal tetap atau OFF dipertahankan.")
                    continue
                assigned = [
                    r
                    for r in duties[key]
                    if r.shift_id == sid
                    or (r.shift_id is None and begin <= r.planned_start and r.planned_end <= finish)
                ]
                if (
                    t.destination_id
                    and assigned
                    and not any(
                        t.destination_id in areas[r.id]
                        if t.service_line == "cleaning"
                        else t.destination_id == r.post_id
                        for r in assigned
                    )
                ):
                    reasons.add("Sudah bertugas di tujuan lain.")
                    continue
                ids = worker.cells.get(key) or ()
                try:
                    proposed = _proposal(ids, sid)
                    worker.validate({key: proposed})
                    if t.service_line == "security":
                        worker.require_qualified(p, day, t.destination_id)
                except (ValidationError, ConflictError) as exc:
                    reasons.add(exc.detail)
                    conflicts += 1
                    continue
                preferred, off = preferences.get(p, (None, None))
                preference = (
                    off == day.weekday(),
                    preferred != sid,
                    preferred is not None and preferred != sid,
                )
                added = 0 if fixed else _paid_minutes(shift)
                over = (
                    max(0, minutes[p] + added - limit) - max(0, minutes[p] - limit) if limit else 0
                )
                load = (
                    over,
                    nights[p] if _night(shift) else 0,
                    weekends[p] if day.weekday() >= 5 else 0,
                    minutes[p],
                )
                priority = (preference, load) if name == "Preferensi" else (load,)
                score = (not assigned, not fixed, priority, names[p].casefold(), p)
                if assigned or fixed:
                    reason = "Mempertahankan penugasan yang sudah ada."
                elif name == "Preferensi" and preferred == sid and off != day.weekday():
                    reason = "Sesuai preferensi shift."
                else:
                    reason = (
                        "Memenuhi syarat dengan mempertimbangkan beban jam, malam dan akhir pekan."
                    )
                ranked.append((score, p, proposed, reason))
            ranked.sort()
            picks = []
            for _, p, proposed, reason in ranked[: t.minimum_people]:
                workers[p].cells[p, day] = proposed
                used.add((p, day, sid))
                if not rules.cells.get((p, day)):
                    count(p, day, shift)
                picks.append(
                    {
                        "employee_id": p,
                        "employee_name": names[p],
                        "reason": reason,
                        "alternative": None,
                    }
                )
            shortage = t.minimum_people - len(picks)
            if picks and not shortage:
                alternatives.append((day, sid, picks, [p for _, p, _, _ in ranked[len(picks) :]]))
            rows.append(
                {
                    "work_date": day,
                    "shift_id": sid,
                    "shift_name": shift.name,
                    "destination_name": destinations.get(
                        (t.service_line, t.destination_id or t.shift_id), t.service_line
                    ),
                    "required": t.minimum_people,
                    "filled": len(picks),
                    "shortage": shortage,
                    "reasons": sorted(reasons or {"Personel layanan tidak mencukupi."})
                    if shortage
                    else [],
                    "picks": picks,
                }
            )
    # Later allocations can invalidate an initially viable replacement.
    for day, sid, picks, candidates in alternatives:
        for p in candidates:
            if (p, day, sid) in used:
                continue
            ids = workers[p].cells.get((p, day)) or ()
            try:
                workers[p].validate({(p, day): _proposal(ids, sid)})
            except (ConflictError, ValidationError):
                continue
            for pick in picks:
                pick["alternative"] = names[p]
            break
    overtime = sum(max(0, m - limit) for m in minutes.values()) if limit else None
    cost = round(overtime * rate / 60) if overtime is not None and rate is not None else None
    return dict(
        name=name,
        rows=rows,
        bko=bko,
        conflicts=conflicts,
        overtime_minutes=overtime,
        estimated_cost=cost,
        **{key: sum(row[key] for row in rows) for key in ("required", "filled", "shortage")},
    )
