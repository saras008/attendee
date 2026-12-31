"""Scoped operational and historical views of patrol rounds."""

import csv
import json
from collections import defaultdict
from datetime import timedelta
from io import StringIO
from uuid import UUID

from sqlalchemy import func, select

from app.core.exceptions import ForbiddenError, ValidationError
from app.guard import service
from app.models.entities import Office, PatrolScan, Shift, User

EXPORT_ROLES = {"super_admin", "hr_admin", "bujp_admin", "korlap"}


async def rounds(db, ctx, *, office_id, date_from, date_to, shift_id, client_id=None):
    if not (ctx.is_super_admin or ctx.roles & service.COMMAND_ROLES):
        raise ForbiddenError("Akses monitoring patroli diperlukan.")
    if not 0 <= (date_to - date_from).days < 31:
        raise ValidationError("Pilih periode antara 1 dan 31 hari.")
    rows = await service.list_route_assignments(
        db, ctx, office_id=office_id, duty_date=date_from, date_to=date_to, shift_id=shift_id, client_id=client_id,
    )
    offices = {item.id: item for item in await db.scalars(
        select(Office).where(Office.id.in_({row["office_id"] for row in rows})),
    )}
    shifts = dict((await db.execute(select(Shift.id, Shift.name)
                  .where(Shift.id.in_({row["shift_id"] for row in rows if row["shift_id"]})))).all())
    first_scans = dict((await db.execute(select(
        PatrolScan.route_assignment_id, func.min(PatrolScan.scanned_at),
    ).where(PatrolScan.route_assignment_id.in_([row["id"] for row in rows]),
            PatrolScan.verification_status.in_(service.PROGRESS_SCAN_STATUSES))
      .group_by(PatrolScan.route_assignment_id))).all())

    actor_ids = {row["finalized_by"] for row in rows if row["finalized_by"]}
    actor_ids.update(UUID(change["changed_by"]) for row in rows for change in row["reassignment_history"] if change.get("changed_by"))
    actor_names = {str(id_): name for id_, name in (await db.execute(
        select(User.id, User.full_name).where(User.id.in_(actor_ids)),
    )).all()}

    now = service._now()
    for row in rows:
        office = offices[row["office_id"]]
        start, end = row["planned_start"], row["planned_end"]
        first_scan = first_scans.get(row["id"])
        vacant = row["employee_id"] is None
        closed = bool(row["finalized_at"])
        ended = bool(end and now >= end)
        if closed:
            status = "completed"
        elif vacant:
            status = "vacant"
        elif ended:
            status = "needs_review"
        elif start and now >= start:
            status = "active" if first_scan else "waiting"
        else:
            status = "scheduled" if start else "unknown"
        flags = []
        if vacant:
            flags.append("vacant")
        elif start and (first_scan or now) > min(start + timedelta(minutes=5), end or start):
            flags.append("late")
        if row["skipped_count"]:
            flags.append("skipped")
        if row["reassignment_history"]:
            flags.append("reassigned")
        if status == "needs_review":
            flags.append("needs_review")
        row["reassignment_history"] = [
            dict(**change, actor_name=actor_names.get(change.get("changed_by"))) for change in row["reassignment_history"]
        ]
        row.update(finalized_by_name=actor_names.get(str(row["finalized_by"])), office_name=office.name, timezone=service._timezone(office).key,
                   shift_name=shifts.get(row["shift_id"]), first_scan_at=first_scan,
                   status=status, exceptions=flags, eligible_for_compliance=ended or closed)
    return rows


def summarize(rows, date_from, date_to):
    def counter():
        return dict(rounds=0, closed_rounds=0, scanned=0, planned=0, late=0, vacant=0,
                    skipped=0, reassigned=0, needs_review=0)

    sites = defaultdict(counter)
    days = {date_from + timedelta(days=index): counter()
            for index in range((date_to - date_from).days + 1)}
    for row in rows:
        for group in (sites[(row["office_id"], row["office_name"])], days[row["duty_date"]]):
            group["rounds"] += 1
            group["closed_rounds"] += bool(row["finalized_at"])
            if row["eligible_for_compliance"]:
                group["planned"] += row["checkpoint_total"]
                group["scanned"] += row["scanned_count"]
            for flag in row["exceptions"]:
                group[flag] += 1
    return dict(
        sites=[dict(office_id=id_, name=name, **counts) for (id_, name), counts in sites.items()],
        trend=[dict(duty_date=day, **counts) for day, counts in days.items()],
    )


def _spreadsheet_value(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False, default=str)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value


def audit_csv(db_rows, *, scans=False):
    if scans:
        fields = (
            "duty_date", "office_name", "assignment_id", "checkpoint_code", "checkpoint_name",
            "employee_id", "employee_name", "scanned_at", "timezone", "finding_status",
            "geofence_status", "incident_status", "incident_priority", "note", "verification_status",
        )
    else:
        fields = (
            "id", "duty_date", "office_name", "timezone", "shift_name", "route_name",
            "employee_id", "employee_name", "planned_start", "planned_end", "first_scan_at",
            "scanned_count", "checkpoint_total", "skipped_count", "status", "exceptions",
            "finalized_at", "finalized_by", "finalized_by_name", "reassignment_history",
        )
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(fields)
    for row in db_rows:
        writer.writerow(_spreadsheet_value(row.get(field)) for field in fields)
    return "\ufeff" + output.getvalue()
