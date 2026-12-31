"""Employee requests for evidence review. A decision never rewrites an attendance event."""

from datetime import datetime, time, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.approval_service import local_context
from app.attendance.services.audit import log_attendance_audit
from app.attendance.services.policy_notices import admins
from app.biometrics.services._common import require_self_employee, utcnow
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import AttendanceClarification as Case
from app.models.entities import AttendanceRecord as Record
from app.models.entities import Employee, Office, PolicyNotice, ReportEdition
from app.models.entities import RosterAssignment as Duty
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.periods import require_open

router = APIRouter(prefix="/attendance/clarifications", tags=["Attendance"])
Database = Annotated[AsyncSession, Depends(get_db)]
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=500)]
OPEN = ("pending", "revision_requested")


class Submission(BaseModel, extra="forbid"):
    request_id: UUID
    assignment_id: UUID | None = None
    record_id: UUID | None = None
    category: Literal["absence", "hours", "assignment", "missing_evidence", "rejection"]
    reason: Note
    evidence: Note


class Decision(BaseModel, extra="forbid"):
    version: int = Field(ge=1)
    decision: Literal["approve", "reject"]
    comments: Note


async def set_scope(db, org):
    await db.execute(
        text("SELECT set_config('attendance.clarification_org', :org, true)"), {"org": str(org)}
    )


async def subject(ctx: Actor, db: Database):
    ctx.assert_read_only()
    person = await require_self_employee(db, ctx)
    if person.organization_id != ctx.organization_id or person.user_id != ctx.user.id:
        raise ForbiddenError("Akun personel tidak sesuai.")
    await set_scope(db, ctx.organization_id)
    return person


async def manager(ctx: Actor, db: Database):
    ctx = local_context(ctx)
    ctx.assert_read_only()
    ctx.assert_org_manage(ctx.organization_id)
    await set_scope(db, ctx.organization_id)
    return ctx


Person = Annotated[Employee, Depends(subject)]
Manager = Annotated[TenantContext, Depends(manager)]


def deadline(anchor):
    return anchor + timedelta(days=get_settings().attendance_clarification_days)


def public(row):
    return {
        "id": row.id,
        "number": "KLR-" + row.id.hex.upper(),
        "record_id": row.record_id,
        "assignment_id": row.assignment_id,
        "duty_date": row.duty_date,
        "category": row.category,
        "reason": row.reason,
        "evidence": row.evidence,
        "status": row.status,
        "deadline": row.deadline,
        "created_at": row.created_at,
        "version": len(row.history),
        "history": [{k: entry[k] for k in ("action", "at", "comments")} for entry in row.history],
    }


def entry(actor, action, now, comments):
    return {"actor": str(actor), "action": action, "at": now.isoformat(), "comments": comments}


async def save(db, row, ctx):
    await db.flush()
    await log_attendance_audit(
        db,
        organization_id=row.organization_id,
        actor_user_id=ctx.user.id,
        action="attendance.clarification." + row.status,
        decision="review" if row.status in OPEN else "success",
        employee_id=row.employee_id,
        attendance_record_id=row.record_id,
        after={
            "id": str(row.id),
            "version": len(row.history),
            "edition_ids": row.edition_ids,
            "assignment_id": str(row.assignment_id) if row.assignment_id else None,
        },
    )
    result = public(row)
    recipients = (
        set(await db.scalars(admins(row.organization_id)))
        if row.status in OPEN
        else {row.submitted_by}
    )
    for recipient in recipients:
        db.add(
            PolicyNotice(
                organization_id=row.organization_id,
                user_id=recipient,
                event=f"clarification:{row.id}:{row.status}",
                email_pending=False,
                push_pending=False,
                message=f"Klarifikasi {result['number']} tanggal {row.duty_date} · "
                + {
                    "revision_requested": "memerlukan revisi resmi",
                    "pending": "menunggu tinjauan",
                    "approved": "disetujui",
                    "rejected": "ditolak",
                }[row.status],
            )
        )
    await db.commit()
    return result


@router.get("/duties")
async def duties(person: Person, db: Database):
    now = utcnow()
    org = person.organization_id
    rows = await db.execute(
        select(Duty, Office, Record.id)
        .join(Office, Office.id == Duty.office_id)
        .outerjoin(
            Record,
            (Record.employee_id == person.id)
            & (Record.organization_id == org)
            & (Record.office_id == Duty.office_id)
            & (Record.roster_assignment_id == Duty.id)
            & (Record.attendance_date == Duty.duty_date),
        )
        .where(
            Duty.organization_id == org,
            Office.organization_id == org,
            Duty.employee_id == person.id,
            Duty.planned_start <= now,
            Duty.planned_end >= now - timedelta(days=get_settings().attendance_clarification_days),
        )
        .order_by(Duty.planned_start.desc(), Duty.id, Record.id)
    )
    options = [
        {
            "assignment_id": d.id,
            "record_id": rid,
            "duty_date": d.duty_date,
            "office_name": office.name,
            "office_timezone": office.timezone,
            "starts_at": d.planned_start.astimezone(local_zone(office.timezone)),
            "ends_at": d.planned_end.astimezone(local_zone(office.timezone)),
            "deadline": deadline(d.planned_end),
        }
        for d, office, rid in rows
    ]
    cutoff = now - timedelta(days=get_settings().attendance_clarification_days)
    standalone = await db.execute(
        select(Record, Office)
        .join(Office, Office.id == Record.office_id)
        .where(
            Record.organization_id == org,
            Office.organization_id == org,
            Record.employee_id == person.id,
            Record.roster_assignment_id.is_(None),
            Record.attendance_date.is_not(None),
            Record.occurred_at <= now,
            (Record.scheduled_check_out >= cutoff)
            | (Record.attendance_date >= cutoff.date() - timedelta(days=1)),
        )
    )
    for record, office in standalone:
        zone = local_zone(office.timezone)
        end = record_end(record, office)
        if deadline(end) >= now:
            options.append(
                {
                    "assignment_id": None,
                    "record_id": record.id,
                    "duty_date": record.attendance_date,
                    "office_name": office.name,
                    "office_timezone": office.timezone,
                    "starts_at": (record.scheduled_check_in or record.occurred_at).astimezone(zone),
                    "ends_at": end.astimezone(zone),
                    "deadline": deadline(end),
                }
            )
    return sorted(options, key=lambda item: item["starts_at"], reverse=True)


def record_end(record, office):
    return record.scheduled_check_out or datetime.combine(
        record.attendance_date + timedelta(days=1), time.min, local_zone(office.timezone)
    )


@router.get("")
async def mine(person: Person, db: Database):
    return [
        {**public(row), "office_timezone": zone}
        for row, zone in await db.execute(
            select(Case, Office.timezone)
            .join(Office, Office.id == Case.office_id)
            .where(
                Office.organization_id == person.organization_id,
                Case.organization_id == person.organization_id,
                Case.employee_id == person.id,
            )
            .order_by(Case.created_at.desc(), Case.id)
        )
    ]


async def target(db, person, payload):
    org = person.organization_id
    record = duty = None
    assignment_id = payload.assignment_id
    if payload.record_id:
        record = await db.scalar(
            select(Record).where(
                Record.organization_id == org,
                Record.employee_id == person.id,
                Record.id == payload.record_id,
            )
        )
        if not record or (assignment_id and assignment_id != record.roster_assignment_id):
            raise NotFoundError("Catatan atau penugasan tidak ditemukan.")
        assignment_id = record.roster_assignment_id
    if assignment_id:
        duty = await db.scalar(
            select(Duty).where(
                Duty.id == assignment_id, Duty.organization_id == org, Duty.employee_id == person.id
            )
        )
        if not duty or (
            record
            and (record.office_id != duty.office_id or record.attendance_date != duty.duty_date)
        ):
            raise NotFoundError("Penugasan tidak ditemukan.")
    if not duty and not record:
        raise ValidationError("Pilih penugasan atau catatan absensi.")
    if payload.category == "rejection" and (
        not record
        or "rejected"
        not in {
            record.attendance_status,
            record.check_in_status,
            record.check_out_status,
            record.approval_status,
        }
    ):
        raise ValidationError("Pilih catatan yang ditolak.")
    if not record and payload.category == "hours":
        raise ValidationError("Pilih catatan jam kerja.")
    office = await db.scalar(
        select(Office)
        .where(Office.id == (duty or record).office_id, Office.organization_id == org)
        .with_for_update()
    )
    day = duty.duty_date if duty else record.attendance_date
    if not office or not day:
        raise ConflictError("Lokasi atau tanggal bertugas belum teridentifikasi.")
    anchor = duty.planned_end if duty else record_end(record, office)
    return office, day, assignment_id, deadline(anchor)


@router.post("", status_code=201)
async def submit(payload: Submission, person: Person, ctx: Actor, db: Database):
    org = person.organization_id
    await db.scalar(
        select(Employee.id)
        .where(Employee.organization_id == org, Employee.id == person.id)
        .with_for_update()
    )
    scope = select(Case).where(Case.organization_id == org, Case.employee_id == person.id)
    prior = await db.scalar(scope.where(Case.request_id == payload.request_id))
    if prior:
        if (prior.category, prior.reason, prior.evidence, prior.record_id) != (
            payload.category,
            payload.reason,
            payload.evidence,
            payload.record_id,
        ) or (payload.assignment_id and prior.assignment_id != payload.assignment_id):
            raise ConflictError("Nomor permintaan telah dipakai untuk data berbeda.")
        return public(prior)
    office, day, assignment, due = await target(db, person, payload)
    now = utcnow()
    if now > due:
        raise ConflictError("Batas waktu klarifikasi terlewati.")
    previous = await db.scalars(
        scope.where(
            Case.assignment_id == assignment if assignment else Case.record_id == payload.record_id,
            Case.category == payload.category,
        )
    )
    for row in previous:
        if row.status in OPEN:
            raise ConflictError("Klarifikasi ini masih menunggu keputusan.")
        if row.evidence.casefold() == payload.evidence.casefold():
            raise ConflictError("Sertakan bukti baru.")
    editions = list(
        await db.scalars(
            select(ReportEdition.id).where(
                ReportEdition.office_id == office.id,
                ReportEdition.start <= day,
                ReportEdition.end >= day,
                ReportEdition.state.in_(("locked", "published")),
            )
        )
    )
    status = "revision_requested" if editions else "pending"
    row = Case(
        organization_id=org,
        office_id=office.id,
        employee_id=person.id,
        submitted_by=ctx.user.id,
        duty_date=day,
        assignment_id=assignment,
        record_id=payload.record_id,
        request_id=payload.request_id,
        reason=payload.reason,
        category=payload.category,
        evidence=payload.evidence,
        deadline=due,
        edition_ids=[str(key) for key in editions],
        created_at=now,
        status=status,
        history=[entry(ctx.user.id, status, now, payload.reason)],
    )
    db.add(row)
    return await save(db, row, ctx)


async def reopened(db, row):
    for key in row.edition_ids:
        old = await db.scalar(
            select(ReportEdition).where(
                ReportEdition.id == UUID(key),
                ReportEdition.office_id == row.office_id,
                ReportEdition.state == "archived",
            )
        )
        if not old:
            return False
        revision = await db.scalar(
            select(ReportEdition).where(
                ReportEdition.office_id == row.office_id,
                ReportEdition.start == old.start,
                ReportEdition.end == old.end,
                ReportEdition.payroll == old.payroll,
                ReportEdition.revision > old.revision,
                ReportEdition.state.notin_(("archived", "cancelled", "published", "locked")),
            )
        )
        if not revision or not revision.history or revision.history[0].get("action") != "reopen":
            return False
    return True


@router.get("/pending")
async def pending(ctx: Manager, db: Database):
    org = ctx.organization_id
    rows = await db.execute(
        select(Case, Employee.full_name, Office.name, Office.timezone)
        .join(Employee, Employee.id == Case.employee_id)
        .join(Office, Office.id == Case.office_id)
        .where(
            Case.organization_id == org,
            Employee.organization_id == org,
            Office.organization_id == org,
            Case.status.in_(OPEN),
        )
        .order_by(Case.created_at, Case.id)
    )
    results = []
    for row, name, site, zone in rows:
        own = row.submitted_by == ctx.user.id or row.employee_id == ctx.employee_id
        results.append(
            {
                **public(row),
                "office_name": site,
                "office_timezone": zone,
                "employee_name": name,
                "submitted_by_me": own,
                "can_decide": not own,
                "can_approve": not own and await reopened(db, row),
            }
        )
    return results


@router.post("/{case_id}/decision")
async def decide(case_id: UUID, payload: Decision, ctx: Manager, db: Database):
    row = await db.scalar(
        select(Case)
        .where(Case.id == case_id, Case.organization_id == ctx.organization_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not row:
        raise NotFoundError("Klarifikasi tidak ditemukan.")
    if row.employee_id == ctx.employee_id or row.submitted_by == ctx.user.id:
        raise ForbiddenError("Keputusan memerlukan peninjau lain.")
    if row.status not in OPEN or len(row.history) != payload.version:
        raise ConflictError("Klarifikasi berubah. Muat ulang.")
    if payload.decision == "approve":
        await require_open(db, row.office_id, row.duty_date)
        if not await reopened(db, row):
            raise ConflictError("Buka revisi resmi terlebih dahulu.")
        row.status = "approved"
    else:
        row.status = "rejected"
    row.history = [*row.history, entry(ctx.user.id, row.status, utcnow(), payload.comments)]
    return await save(db, row, ctx)
