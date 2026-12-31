"""Employee schedule responses never change attendance or the published allocation."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import primary_office_id
from app.biometrics.services._common import require_self_employee
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import Employee, Office, PolicyNotice, Shift
from app.models.entities import EmployeeDailyShift as Cell
from app.models.entities import ShiftScheduleWeek as Week
from app.models.shift_response import ShiftResponse
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit

router = APIRouter(prefix="/shift-matrix", tags=["Shift Matrix"])
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]


async def notify_publication(db, office, eligible_changes, published_at):
    people = {person for person, _ in eligible_changes}
    if not people:
        return
    users = await db.scalars(
        select(Employee.user_id)
        .where(
            Employee.organization_id == office.organization_id,
            Employee.id.in_(people),
            Employee.user_id.is_not(None),
            Employee.status == "active",
            Employee.deleted_at.is_(None),
        )
        .distinct()
    )
    first = min(day for _, day in eligible_changes)
    monday = first - timedelta(days=first.weekday())
    for user in users:
        db.add(
            PolicyNotice(
                organization_id=office.organization_id,
                user_id=user,
                event=f"schedule:{office.id}:{published_at.isoformat()}",
                message=f"Jadwal pekan {monday:%d/%m/%Y} diperbarui. Periksa Jadwal saya dan berikan respons.",
                email_pending=False,
            )
        )


class Answer(BaseModel, extra="forbid"):
    cell_id: UUID
    cell_version: AwareDatetime
    shift_id: UUID
    status: Literal["read", "ready", "issue", "swap"]
    note: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
        | None
    ) = None
    expected_responded_at: AwareDatetime | None


async def _self(db, ctx):
    ctx.assert_read_only()
    person = await require_self_employee(db, ctx)
    if person.user_id != ctx.user.id or person.organization_id != ctx.organization_id:
        raise ForbiddenError("Akun personel tidak sesuai.")
    office_id = await primary_office_id(db, person.id)
    office = await db.scalar(
        select(Office).where(
            Office.id == office_id,
            Office.organization_id == person.organization_id,
            Office.deleted_at.is_(None),
            Office.status == "active",
        )
    )
    if not office:
        raise ForbiddenError("Lokasi tidak tersedia.")
    return person, office


def _cells(office):
    return select(Cell).where(
        Cell.organization_id == office.organization_id,
        Cell.shift_id.is_not(None),
        Cell.shift_id.in_(
            select(Shift.id).where(
                Shift.organization_id == office.organization_id, Shift.office_id == office.id
            )
        ),
        select(Week.id)
        .where(
            Week.office_id == office.id,
            Week.organization_id == office.organization_id,
            Week.status == "published",
            Week.week_start <= Cell.work_date,
            Week.week_start + 6 >= Cell.work_date,
        )
        .exists(),
    )


def _slots(cell):
    return [cell.shift_id, *(UUID(value) for value in cell.additional_shift_ids)]


async def _list(db, office, scope, start, end):
    query = (
        _cells(office)
        .add_columns(Employee.full_name)
        .join(Employee, Employee.id == Cell.employee_id)
        .where(
            Cell.employee_id.in_(scope),
            Cell.work_date.between(start, end),
            Employee.organization_id == office.organization_id,
        )
        .order_by(Cell.work_date, Employee.full_name, Employee.id)
    )
    rows = (await db.execute(query)).all()
    if not rows:
        return []
    shifts = {
        s.id: s
        for s in await db.scalars(
            select(Shift).where(
                Shift.organization_id == office.organization_id, Shift.office_id == office.id
            )
        )
    }
    replies = {
        (r.cell_id, r.cell_version, r.employee_id, r.shift_id): r
        for r in await db.scalars(
            select(ShiftResponse).where(
                ShiftResponse.organization_id == office.organization_id,
                ShiftResponse.cell_id.in_([cell.id for cell, _ in rows]),
                ShiftResponse.employee_id.in_(scope),
            )
        )
    }
    result = []
    for cell, name in rows:
        for sid in _slots(cell):
            shift = shifts.get(sid)
            if not shift:
                continue
            r = replies.get((cell.id, cell.updated_at, cell.employee_id, sid))
            result.append(
                {
                    "cell_id": cell.id,
                    "cell_version": cell.updated_at,
                    "employee_id": cell.employee_id,
                    "employee_name": name,
                    "work_date": cell.work_date,
                    "shift_id": sid,
                    "shift_name": shift.name,
                    "start_time": shift.start_time,
                    "end_time": shift.end_time,
                    "crosses_midnight": shift.crosses_midnight
                    or shift.end_time <= shift.start_time,
                    "status": r.status if r else "pending",
                    "note": r.note if r else None,
                    "responded_at": r.responded_at if r else None,
                }
            )
    return result


@router.get("/responses")
async def team(office_id: UUID, week_start: date, ctx: Actor, db: Database):
    ctx.assert_read_only()
    matrix._require_monday(week_start)
    office = await matrix._office_in_scope(db, ctx, office_id)
    scope = (
        matrix._employee_scope(ctx, office).where(Employee.employment_status == "active").subquery()
    )
    return await _list(db, office, select(scope.c.id), week_start, week_start + timedelta(days=6))


@router.get("/responses/me")
async def mine(ctx: Actor, db: Database, week_start: date | None = None):
    person, office = await _self(db, ctx)
    today = datetime.now(local_zone(office.timezone)).date()
    monday = week_start or today - timedelta(days=today.weekday())
    matrix._require_monday(monday)
    return {
        "week_start": monday,
        "rows": await _list(db, office, [person.id], monday, monday + timedelta(days=6)),
    }


@router.post("/responses/me")
async def respond(payload: Answer, ctx: Actor, db: Database, request: Request):
    person, office = await _self(db, ctx)
    needs_note = payload.status in ("issue", "swap")
    if needs_note != bool(payload.note):
        raise ValidationError("Sertakan alasan hanya untuk kendala atau permintaan tukar.")
    cell = await db.scalar(
        _cells(office)
        .where(Cell.employee_id == person.id, Cell.id == payload.cell_id)
        .with_for_update()
    )
    if (
        not cell
        or cell.updated_at != payload.cell_version
        or payload.shift_id not in _slots(cell)
        or not await db.scalar(
            select(Shift.id).where(
                Shift.id == payload.shift_id,
                Shift.organization_id == office.organization_id,
                Shift.office_id == office.id,
            )
        )
    ):
        raise ConflictError("Jadwal telah berubah. Muat ulang jadwal.")
    record = await db.scalar(
        select(ShiftResponse).where(
            ShiftResponse.organization_id == office.organization_id,
            ShiftResponse.employee_id == person.id,
            ShiftResponse.cell_id == cell.id,
            ShiftResponse.cell_version == cell.updated_at,
            ShiftResponse.shift_id == payload.shift_id,
        )
    )
    if record and (record.status, record.note) == (payload.status, payload.note):
        return {"status": record.status, "responded_at": record.responded_at}
    if (record.responded_at if record else None) != payload.expected_responded_at:
        raise ConflictError("Respons sudah berubah. Muat ulang jadwal.")
    if not record:
        record = ShiftResponse(
            organization_id=office.organization_id,
            employee_id=person.id,
            cell_id=cell.id,
            cell_version=cell.updated_at,
            shift_id=payload.shift_id,
        )
        db.add(record)
    before = record.status
    record.status = payload.status
    record.note = payload.note
    record.responded_at = datetime.now(UTC)
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="shift_matrix.responded",
        resource_type="shift_response",
        resource_id=record.id,
        organization_id=office.organization_id,
        before={"status": before},
        after={
            "status": record.status,
            "work_date": cell.work_date.isoformat(),
            "shift_id": str(payload.shift_id),
        },
        request=request,
    )
    result = {"status": record.status, "responded_at": record.responded_at}
    await db.commit()
    return result
