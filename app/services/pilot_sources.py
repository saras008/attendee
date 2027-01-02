"""Private worker input only. No HTTP handler or mobile-supplied authorization."""

from typing import Literal
from uuid import UUID, uuid5

from pydantic import UUID4, AwareDatetime, PositiveInt
from sqlalchemy import and_, select

from app.models.entities import AttendanceEvent as Event
from app.models.entities import AttendanceRecord as Attendance
from app.models.entities import EmployeeOffice
from app.services.pilot_feed import ClientWindow, Diagnostics, assemble
from app.services.pilot_metrics import Export, Receipt, Record


class Participant(Record):
    employee: UUID
    binding: UUID | None = None  # Required for authenticated HTTP handoff.
    namespace: UUID4
    site: UUID
    build: PositiveInt


class Verification(Record):
    restored_record: UUID | None
    evidence: Literal["verified", "missing", "not_required", "unknown"]


class Aggregate(Diagnostics):
    partition: UUID
    site: UUID
    build: PositiveInt


class Observations(Record):
    organization: UUID
    start: AwareDatetime
    end: AwareDatetime
    participants: list[Participant]
    # Indexed by event UUID from an independent recovery/evidence audit.
    checks: dict[UUID, Verification]
    diagnostics: list[Aggregate]


def _aggregate(samples, start, end):
    if not samples:
        return None
    for part in samples:
        if not (
            start <= part.reported_at <= end
            and part.crashed_sessions <= part.measured <= part.sessions
        ):
            raise ValueError("invalid diagnostics")
    return Diagnostics(
        reported_at=min(s.reported_at for s in samples),
        sessions=sum(s.sessions for s in samples),
        measured=sum(s.measured for s in samples),
        crashed_sessions=sum(s.crashed_sessions for s in samples),
    )


async def collect(
    db,
    observations: Observations,
    server: Export,
    client: ClientWindow,
    org: UUID,
    scope: set[tuple[UUID, int]],
    now,
    *,
    owners: dict[UUID, UUID] | None = None,
):
    # Validate all independent windows before reading the database.
    server = server.model_copy(deep=True)
    client = client.model_copy(deep=True)
    assemble(server, client, org, scope, now)
    members = observations.participants
    by_person = {p.employee: p for p in members}
    parts = observations.diagnostics
    if (
        observations.organization != org
        or observations.start != server.start
        or observations.end != server.end
        or len(by_person) != len(members)
        or len({p.namespace for p in members}) != len(members)
        or {(p.site, p.build) for p in members} != scope
        or not {(p.site, p.build) for p in parts}.issubset(scope)
        or len({p.partition for p in parts}) != len(parts)
        or any(c.receipts or "server" in c.reported for c in server.cohorts)
        or any(c.diagnostics is not None for c in client.cohorts)
    ):
        raise ValueError("ambiguous observation scope")
    for c in client.cohorts:
        c.diagnostics = _aggregate(
            [p for p in parts if (p.site, p.build) == (c.site, c.build)], server.start, server.end
        )
    placements = await db.execute(
        select(EmployeeOffice.employee_id, EmployeeOffice.office_id).where(
            EmployeeOffice.organization_id == org, EmployeeOffice.employee_id.in_(by_person)
        )
    )
    if not {(p.employee, p.site) for p in members} <= set(placements):
        raise ValueError("unverified participant")
    groups = {(g.site, g.build): g for g in server.cohorts}
    # Fetch *all* in/out events for the roster. Filtering by the supplied
    # transaction list here would conceal missing attempts on the client.
    rows = await db.execute(
        select(
            Event.id,
            Event.employee_id,
            Event.idempotency_key,
            Event.event_type,
            Event.server_received_at,
            Event.metadata_json["attendance_status"].as_string(),
            Attendance.id,
            Attendance.office_id,
            Attendance.roster_assignment_id,
            Attendance.schedule_id,
            Attendance.attendance_date,
        )
        .outerjoin(
            Attendance,
            and_(
                Attendance.id == Event.attendance_record_id,
                Attendance.employee_id == Event.employee_id,
                Attendance.organization_id == org,
            ),
        )
        .where(
            Event.organization_id == org,
            Event.employee_id.in_(by_person),
            Event.server_received_at.between(server.start, server.end),
            Event.event_type.in_(("check_in", "check_out")),
        )
        .order_by(Event.id)
    )
    seen = set()
    rejected = set()
    for event, person, key, kind, received, status, record, office, roster, schedule, day in rows:
        p = by_person[person]
        if office != p.site or not record:
            raise ValueError("unverified event scope")
        alias = uuid5(p.namespace, key)
        if owners is not None and alias in owners and owners[alias] != person:
            raise ValueError("participant receipt mismatch")
        if status == "rejected":
            rejected.add((p.site, p.build, alias))
            continue
        if status not in ("present", "late", "pending_review", "accepted") or not (
            roster or schedule or day
        ):
            raise ValueError("unverified attendance result")
        check = observations.checks.get(event)
        if not check:
            raise ValueError("missing independent audit")
        seen.add(event)
        assignment = str(roster) if roster else f"{schedule}/{day}"
        groups[p.site, p.build].receipts.append(
            Receipt(
                transaction=alias,
                assignment=uuid5(p.namespace, f"assignment/{assignment}"),
                action="in" if kind == "check_in" else "out",
                accepted=received,
                receipt=uuid5(p.namespace, f"event/{event}"),
                server_record=uuid5(p.namespace, f"record/{record}"),
                restored_record=uuid5(p.namespace, f"record/{check.restored_record}")
                if check.restored_record
                else None,
                evidence=check.evidence,
            )
        )
    business = {
        (c.site, c.build, item.transaction)
        for c in client.cohorts
        for item in c.submissions
        if item.outcome == "business"
    }
    if business != rejected:
        raise ValueError("unconfirmed business exclusions")
    if observations.checks.keys() != seen:
        raise ValueError("unexpected audit result")
    for g in server.cohorts:
        g.reported["server"] = server.end
    return assemble(server, client, org, scope, now)
