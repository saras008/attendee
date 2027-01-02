"""Resolve report calendar ownership without using a later transfer as a historical assignment."""

from collections import defaultdict
from datetime import timedelta
from uuid import UUID

from sqlalchemy import and_, select

from app.core.timezones import local_zone
from app.models.entities import (
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    EmploymentExit,
    Office,
    PlacementChange,
    ShiftScheduleWeek,
)


async def calendar_context(db, employees, sites, now):
    offices = {
        row.id: row
        for row in await db.execute(
            select(Office.id, Office.organization_id, Office.timezone).where(Office.id.in_(sites))
        )
    }
    history = defaultdict(list)
    for item in await db.scalars(
        select(PlacementChange)
        .where(PlacementChange.employee_id.in_(employees), PlacementChange.state == "applied")
        .order_by(PlacementChange.effective_at, PlacementChange.recorded_at, PlacementChange.id)
    ):
        primary = next((UUID(loc["id"]) for loc in item.locations if loc.get("primary")), None)
        history[item.employee_id].append((item, primary))
    exits = dict(
        (
            await db.execute(
                select(EmploymentExit.employee_id, EmploymentExit.effective_at)
                .where(
                    EmploymentExit.employee_id.in_(employees),
                    EmploymentExit.state.in_(("scheduled", "handover", "completed")),
                )
                .order_by(EmploymentExit.effective_at)
            )
        ).all()
    )

    def resolve(person, day, current, zone):
        if person.hire_date and day < person.hire_date:
            return None
        changes = history[person.id]
        site = current
        if changes:
            first, initial = changes[0]
            # Initial and imported snapshots describe existing employment, including
            # backfilled calendars. A legacy transfer can also carry its source.
            previous = (first.impact.get("from") or {}).get("id")
            site = initial if first.kind in ("initial", "import") else None
            if previous:
                site = UUID(previous)
            for change, primary in changes:
                clock = local_zone(change.impact.get("timezone") or zone)
                if change.effective_at.astimezone(clock).date() <= day:
                    site = primary
        office = offices.get(site)
        if not office or office.organization_id != person.organization_id:
            return None
        cutoff = exits.get(person.id)
        if cutoff and (person.employment_status != "active" or cutoff > now):
            if day >= cutoff.astimezone(local_zone(office.timezone)).date():
                return None
        elif person.status != "active" or person.employment_status != "active":
            return None
        return office

    return resolve


async def published_off_days(db, employee_scope, sites, start, end, now):
    """OFF has no shift foreign key. Use the office at the time of publication's duty date."""
    cell = EmployeeDailyShift
    rows = (
        await db.execute(
            select(Employee, cell.work_date, EmployeeOffice.office_id, Office.timezone)
            .select_from(cell)
            .join(
                Employee,
                and_(
                    cell.employee_id == Employee.id,
                    cell.organization_id == Employee.organization_id,
                ),
            )
            .outerjoin(
                EmployeeOffice,
                and_(
                    EmployeeOffice.employee_id == Employee.id, EmployeeOffice.is_primary.is_(True)
                ),
            )
            .outerjoin(Office, Office.id == EmployeeOffice.office_id)
            .where(
                cell.employee_id.in_(employee_scope),
                cell.work_date.between(start, end),
                cell.shift_id.is_(None),
            )
        )
    ).all()
    if not rows:
        return
    site_at = await calendar_context(db, {row[0].id for row in rows}, sites, now)
    week = ShiftScheduleWeek
    published = set(
        (
            await db.execute(
                select(week.office_id, week.week_start).where(
                    week.office_id.in_(sites),
                    week.status == "published",
                    week.week_start <= end,
                    week.week_start + 6 >= start,
                )
            )
        ).all()
    )
    for person, day, office, zone in rows:
        site = site_at(person, day, office, zone)
        if site and (site.id, day - timedelta(days=day.weekday())) in published:
            yield person.id, site.id, day
