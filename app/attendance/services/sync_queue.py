"""Server-observed offline permissions and unresolved, signed late submissions."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import String, and_, case, cast, func, literal, or_, select, union_all

from app.attendance.repositories import add_exception
from app.attendance.schemas import EmergencyAttendance
from app.attendance.services import emergency
from app.attendance.services.approval_service import reviewer_context
from app.biometrics.services._common import utcnow
from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import AttendanceEvent, Employee, Office
from app.models.entities import AttendanceException as Case
from app.models.entities import AttendanceRecord as Record
from app.models.entities import AttendanceSession as Session
from app.models.entities import OfflineGrant as Grant
from app.permissions.context import HR_ADMIN, SUPER_ADMIN
from app.repositories.base import pages

LATE = "offline_manual_review"


def open_grants(now):
    # This deadline is only an upper bound: the actual capture time is unknown.
    minutes = func.least(
        1440,
        get_settings().attendance_offline_window_minutes,
        Grant.policy["offline_window_minutes"].as_integer(),
    )
    deadline = Grant.capture_until + func.make_interval(0, 0, 0, 0, 0, minutes)
    return (
        select(Grant.assignment_id)
        .join(Session, Session.id == Grant.session_id)
        .where(
            Grant.consumed_at.is_(None),
            Session.status == "issued",
            deadline >= now,
        )
    )


async def unresolved_duties(db, assignment_ids, now):
    if not assignment_ids:
        return set()
    waiting = open_grants(now).where(Grant.assignment_id.in_(assignment_ids))
    manual = (
        select(Grant.assignment_id)
        .join(Session, Session.id == Grant.session_id)
        .join(Case, Case.details["grant"].as_string() == cast(Grant.id, String))
        .where(
            Case.organization_id == Session.organization_id,
            Case.employee_id == Session.employee_id,
            Case.code == LATE,
            Case.status == "open",
            Grant.consumed_at.is_(None),
            Grant.assignment_id.in_(assignment_ids),
        )
    )
    return set(await db.scalars(waiting.union(manual)))


async def register_late(db, ctx, employee, grant, item):
    # authorize has locked this grant and checked the binding, session and signature.
    existing = await db.scalar(
        select(Case.id).where(
            Case.organization_id == ctx.organization_id,
            Case.employee_id == employee.id,
            Case.code == LATE,
            Case.details["grant"].as_string() == str(grant.id),
        )
    )
    if not existing:
        await add_exception(
            db,
            organization_id=ctx.organization_id,
            employee_id=employee.id,
            code=LATE,
            severity="warning",
            details={"grant": str(grant.id), "at": item.device_timestamp.isoformat()},
        )


def grant_rows(org):
    return (
        select(Grant, Session, Case)
        .join(Session, Session.id == Grant.session_id)
        .outerjoin(
            Case,
            and_(
                Case.code == LATE,
                Case.status == "open",
                Case.organization_id == Session.organization_id,
                Case.employee_id == Session.employee_id,
                Case.details["grant"].as_string() == cast(Grant.id, String),
            ),
        )
        .where(Session.organization_id == org, Grant.consumed_at.is_(None))
    )


async def queue(db, ctx, page, page_size, office_id=None, *, now=None):
    now = now or utcnow()
    ctx = reviewer_context(ctx, emergency_submission=True)
    org = ctx.organization_id
    valid = open_grants(now).with_only_columns(Grant.id)
    # An unused permit does not establish that an employee has captured evidence.
    permits = (
        grant_rows(org)
        .where(or_(Case.id.is_not(None), Grant.id.in_(valid)))
        .with_only_columns(
            Session.employee_id.label("person"),
            Session.office_id.label("site"),
            Grant.workday.label("day"),
            Session.event_type.label("kind"),
            Grant.issued_at.label("seen"),
            Case.id.label("case_id"),
            Grant.assignment_id.label("duty"),
            literal(False).label("received"),
            Case.details["at"].as_string().label("capture"),
        )
    )
    pending = (
        select(
            Record.employee_id,
            Record.office_id,
            Record.attendance_date,
            AttendanceEvent.event_type,
            AttendanceEvent.server_received_at,
            literal(None),
            Record.roster_assignment_id,
            literal(True),
            literal(None),
        )
        .join(AttendanceEvent, AttendanceEvent.attendance_record_id == Record.id)
        .where(
            Record.organization_id == org,
            Record.approval_status == "pending",
            AttendanceEvent.organization_id == org,
            AttendanceEvent.employee_id == Record.employee_id,
            AttendanceEvent.source.in_(("offline", "emergency")),
            AttendanceEvent.event_type
            == case((Record.check_out_status == "pending_review", "check_out"), else_="check_in"),
        )
    )
    rows = union_all(permits, pending).subquery()
    statement = (
        select(rows, Employee.full_name, Office.name, Office.timezone)
        .join(Office, Office.id == rows.c.site)
        .join(Employee, Employee.id == rows.c.person)
        .where(
            Office.organization_id == org,
            Office.deleted_at.is_(None),
            Employee.organization_id == org,
            Employee.deleted_at.is_(None),
            Employee.id != ctx.employee_id if ctx.employee_id else True,
        )
    )
    if office_id:
        if not ctx.can_access_office(org, office_id):
            raise ForbiddenError("Lokasi tidak diizinkan.")
        statement = statement.where(rows.c.site == office_id)
    if not ctx.roles & {HR_ADMIN, SUPER_ADMIN}:
        statement = statement.where(
            Employee.manager_id == ctx.employee_id,
            rows.c.site.in_(ctx.office_ids or ctx.employee_office_ids),
        )
    total = await db.scalar(select(func.count()).select_from(statement.subquery()))
    result = await db.execute(
        statement.order_by(rows.c.seen.desc(), rows.c.person, rows.c.kind)
        .limit(page_size)
        .offset((page - 1) * page_size)
    )
    items = []
    for r in result:
        items.append(
            {
                "employee_name": r.full_name,
                "office_name": r.name,
                "office_timezone": r.timezone,
                "workday": r.day,
                "event_type": r.kind,
                "seen_at": r.seen,
                "capture_at": r.capture,
                "state": "manual" if r.case_id else ("review" if r.received else "waiting"),
                "case_id": r.case_id if r.duty else None,
            }
        )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages(total, page_size),
    }


class Witness(BaseModel, extra="forbid", str_strip_whitespace=True):
    reason: str = Field(min_length=5, max_length=500)
    evidence: str = Field(min_length=10, max_length=1000)
    identity_check: Literal["employee_badge", "in_person_roster"]
    identity_verified: Literal[True]


async def submit_manual(db, ctx, key: UUID, witness: Witness):
    ctx = reviewer_context(ctx, emergency_submission=True)
    # Follow the same employee -> grant lock order as the sync handler.
    org = ctx.organization_id
    person = await db.scalar(
        select(Case.employee_id).where(
            Case.organization_id == org, Case.code == LATE, Case.id == key
        )
    )
    if not person:
        raise ForbiddenError("Kasus tidak tersedia.")
    await db.scalar(
        select(Employee.id)
        .where(Employee.organization_id == org, Employee.id == person)
        .with_for_update()
    )
    row = (
        await db.execute(grant_rows(org).where(Case.id == key).with_for_update(of=Grant))
    ).one_or_none()
    if not row:
        raise ConflictError("Kasus sudah berubah. Muat ulang antrean.")
    grant, session, case_row = row
    if not grant.assignment_id:
        raise ConflictError("Penugasan harus diverifikasi terlebih dahulu.")
    payload = EmergencyAttendance(
        **witness.model_dump(),
        employee_id=session.employee_id,
        assignment_id=grant.assignment_id,
        event_type=session.event_type,
        event_time=datetime.fromisoformat(case_row.details["at"]),
        idempotency_key=f"manual-{key}",
    )
    record_id = await emergency.submit(db, ctx, payload)
    record = await db.get(Record, record_id)
    record.verification_metadata = {**record.verification_metadata, "late_sync_case": str(key)}
    case_row.attendance_record_id = record_id
    case_row.status = "resolved"
    case_row.resolved_by = ctx.user.id
    case_row.resolved_at = grant.consumed_at = utcnow()
    await db.commit()
    return {"status": "pending_review", "record_id": record_id}
