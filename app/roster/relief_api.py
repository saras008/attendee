"""Relief preserves the checked-in duty. Each worker supplies separate evidence."""

from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import AwareDatetime, BaseModel, StringConstraints
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.entities import (
    AttendanceRecord,
    Employee,
    PolicyNotice,
    RosterHandover,
    RosterPost,
    Shift,
)
from app.models.entities import RosterAssignment as Duty
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.roster import candidates, service
from app.roster.schemas import BkoAssignmentCreate
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit

router = APIRouter(prefix="/roster/assignments", tags=["Roster"])
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]


class Relief(BaseModel, extra="forbid"):
    replacement_employee_id: UUID
    planned_start: AwareDatetime
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


async def _scope(db, ctx, duty_id, lock=False):
    ctx.assert_read_only()
    query = select(Duty).where(Duty.id == duty_id, Duty.organization_id == ctx.organization_id)
    duty = await db.scalar(query.with_for_update() if lock else query)
    if not duty:
        raise NotFoundError("Penugasan tidak ditemukan.")
    office = await matrix._office_in_scope(db, ctx, duty.office_id)
    scope = (
        matrix._employee_scope(ctx, office)
        .where(Employee.service_line == duty.service_line)
        .subquery()
    )
    if not await db.scalar(select(scope.c.id).where(scope.c.id == duty.employee_id)):
        raise ForbiddenError("Penugasan di luar tim Anda.")
    return office, scope, duty


async def _record(db, duty):
    if not duty.attendance_record_id:
        return None
    return await db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.id == duty.attendance_record_id,
            AttendanceRecord.organization_id == duty.organization_id,
            AttendanceRecord.office_id == duty.office_id,
            AttendanceRecord.employee_id == duty.employee_id,
            AttendanceRecord.roster_assignment_id == duty.id,
            AttendanceRecord.actual_check_in.is_not(None),
            AttendanceRecord.status != "rejected",
            AttendanceRecord.check_in_status != "rejected",
        )
    )


def _minutes(duty, intervals, now):
    """Union of the actual windows, clipped to the elapsed part of the slot."""
    first, last = duty.planned_start, min(now, duty.planned_end)
    cursor = first
    covered = overlap = timedelta()
    for left, right in sorted(
        (row["actual_start"], row["actual_end"] or now) for row in intervals if row["actual_start"]
    ):
        left, right = max(left, first), min(right, last)
        if left >= right:
            continue
        overlap += max(timedelta(), min(cursor, right) - left)
        covered += max(timedelta(), right - max(left, cursor))
        cursor = max(cursor, right)
    return {
        "covered_minutes": covered // timedelta(minutes=1),
        "overlap_minutes": overlap // timedelta(minutes=1),
        "gap_minutes": max(timedelta(), last - first - covered) // timedelta(minutes=1),
    }


async def _view(db, scope, duty, link):
    if not link or link.metadata_json.get("midshift") is not True:
        return None
    incoming = await db.scalar(
        select(Duty).where(
            Duty.id == link.incoming_assignment_id,
            Duty.employee_id == link.incoming_employee_id,
            Duty.organization_id == duty.organization_id,
            Duty.office_id == duty.office_id,
            Duty.post_id == duty.post_id,
            Duty.employee_id.in_(select(scope.c.id)),
        )
    )
    if not incoming:
        raise ForbiddenError("Penerima di luar tim Anda.")
    intervals = []
    for row in (duty, incoming):
        record = await _record(db, row)
        name = await db.scalar(
            select(Employee.full_name).where(
                Employee.id == row.employee_id, Employee.organization_id == duty.organization_id
            )
        )
        intervals.append(
            {
                "employee_id": row.employee_id,
                "employee_name": name,
                "actual_start": record.actual_check_in if record else None,
                "actual_end": record.actual_check_out if record else None,
            }
        )
    return {
        "id": link.id,
        "outgoing_assignment_id": duty.id,
        "incoming_assignment_id": incoming.id,
        "status": link.status,
        "intervals": intervals,
        **_minutes(duty, intervals, datetime.now(UTC)),
    }


@router.get("/{assignment_id}/relief")
async def get(assignment_id: UUID, db: Database, ctx: Actor):
    _, scope, duty = await _scope(db, ctx, assignment_id)
    return await _view(db, scope, duty, await service._latest_handover(db, duty.id))


@router.post("/{assignment_id}/relief")
async def create(assignment_id: UUID, body: Relief, request: Request, db: Database, ctx: Actor):
    office, scope, duty = await _scope(db, ctx, assignment_id, lock=True)
    if duty.service_line == "driver":
        raise ValidationError("Penggantian Driver harus mengikuti persetujuan kontrak.")
    person = body.replacement_employee_id
    if person == duty.employee_id or not await db.scalar(
        select(scope.c.id).where(scope.c.id == person)
    ):
        raise ForbiddenError("Pilih penerima berbeda dalam tim Anda.")
    evidence = await _record(db, duty)
    now = datetime.now(UTC)
    if (
        not evidence
        or duty.status not in ("checked_in", "checked_out")
        or not duty.planned_start <= now < duty.planned_end
        or not evidence.actual_check_in <= now
    ):
        raise ConflictError("Penggantian memerlukan bukti masuk pada shift yang berjalan.")
    if (
        not max(duty.planned_start, evidence.actual_check_in)
        < body.planned_start
        < duty.planned_end
    ):
        raise ValidationError(
            "Waktu penggantian harus setelah petugas masuk dan sebelum shift selesai."
        )
    if await service._latest_handover(db, duty.id):
        raise ConflictError("Serah terima sudah tercatat.")
    post = await db.scalar(
        select(RosterPost).where(
            RosterPost.id == duty.post_id,
            RosterPost.organization_id == office.organization_id,
            RosterPost.office_id == office.id,
            RosterPost.service_line == duty.service_line,
        )
    )
    if not post or (
        duty.shift_id
        and not await db.scalar(
            select(Shift.id).where(
                Shift.id == duty.shift_id,
                Shift.office_id == office.id,
                Shift.organization_id == office.organization_id,
                Shift.status == "active",
            )
        )
    ):
        raise ConflictError("Periksa pos dan template lokasi penugasan.")
    payload = BkoAssignmentCreate(
        office_id=office.id,
        post_id=post.id,
        replacement_employee_id=person,
        replaces_employee_id=duty.employee_id,
        shift_id=duty.shift_id,
        duty_date=duty.duty_date,
        planned_start=body.planned_start,
        planned_end=duty.planned_end,
        reason=body.reason,
        idempotency_key=str(duty.id),
    )
    assessment = await candidates.assess(db, office, post, payload, duty_start=duty.planned_start)
    if assessment["cross_site"] or assessment["overtime_minutes"]:
        raise ConflictError(
            "Penggantian lintas lokasi atau lembur memerlukan persetujuan terpisah."
        )
    incoming = Duty(
        organization_id=office.organization_id,
        office_id=office.id,
        employee_id=person,
        post_id=post.id,
        service_line=post.service_line,
        duty_date=duty.duty_date,
        shift_id=duty.shift_id,
        planned_start=body.planned_start,
        planned_end=duty.planned_end,
        status="assigned",
        source="relief",
        created_by=ctx.user.id,
    )
    db.add(incoming)
    await db.flush()
    link = RosterHandover(
        organization_id=office.organization_id,
        office_id=office.id,
        post_id=post.id,
        outgoing_assignment_id=duty.id,
        incoming_assignment_id=incoming.id,
        incoming_employee_id=person,
        status="pending",
        notes=body.reason,
        metadata_json={"midshift": True},
    )
    db.add(link)
    await db.flush()
    for user in await db.scalars(
        select(Employee.user_id).where(
            Employee.organization_id == office.organization_id,
            Employee.id.in_([person, duty.employee_id]),
            Employee.user_id.is_not(None),
        )
    ):
        db.add(
            PolicyNotice(
                organization_id=office.organization_id,
                user_id=user,
                event=f"relief:{link.id}",
                message="Ada pergantian petugas. Periksa roster dan serah terima Anda.",
                email_pending=False,
            )
        )
    await log_audit(
        db,
        ctx,
        action="roster.relief_assigned",
        resource_type="roster_handover",
        resource_id=link.id,
        organization_id=office.organization_id,
        after={"outgoing_assignment_id": str(duty.id), "incoming_assignment_id": str(incoming.id)},
        request=request,
    )
    result = await _view(db, scope, duty, link)
    await db.commit()
    return result
