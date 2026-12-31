"""Bilateral mobile schedule swaps. Only final independent review changes duties."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import AwareDatetime, BaseModel, StrictBool, StringConstraints
from sqlalchemy import select, tuple_
from sqlalchemy.dialects.postgresql import insert

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.guard import weekly_planning
from app.models.entities import (
    Employee,
    Office,
    PatrolRouteAssignment,
    PolicyNotice,
    RosterAssignment,
    Shift,
    ShiftExceptionRequest,
)
from app.models.entities import EmployeeDailyShift as Cell
from app.models.shift_swap import ShiftSwap as Swap
from app.schedules.response_api import Actor, Database, _self, _slots, notify_publication
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit

router = APIRouter(prefix="/shift-matrix/swaps", tags=["Shift Matrix"])
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]


class Slot(BaseModel, extra="forbid"):
    cell_id: UUID
    cell_version: AwareDatetime
    shift_id: UUID


class Proposal(Slot):
    peer_number: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
    ]
    reason: Reason


class Reply(BaseModel, extra="forbid"):
    approve: StrictBool
    slot: Slot | None = None


class Decision(BaseModel, extra="forbid"):
    approve: StrictBool
    note: Reason


def _people(office):
    return select(Employee).where(
        Employee.organization_id == office.organization_id,
        matrix._primary_office() == office.id,
        Employee.status == "active",
        Employee.employment_status == "active",
        Employee.deleted_at.is_(None),
        Employee.user_id.is_not(None),
    )


def _label(shift):
    next_day = " (+1)" if shift.crosses_midnight or shift.end_time <= shift.start_time else ""
    return f"{shift.name} · {shift.start_time:%H:%M}–{shift.end_time:%H:%M}{next_day}"


async def _lock(db, office, start):
    site = await db.scalar(
        select(Office)
        .where(
            Office.id == office.id,
            Office.organization_id == office.organization_id,
            Office.status == "active",
            Office.deleted_at.is_(None),
        )
        .with_for_update(key_share=True)
        .execution_options(populate_existing=True)
    )
    if not site:
        raise ConflictError("Lokasi tidak aktif.")
    week = await db.scalar(
        matrix._week_query(site, start).with_for_update().execution_options(populate_existing=True)
    )
    if not week or week.status != "published":
        raise ConflictError("Pekan ini belum diterbitkan.")
    return week


async def _slot(db, office, person, slot):
    cell = await db.scalar(
        select(Cell).where(
            Cell.organization_id == office.organization_id,
            Cell.employee_id == person.id,
            Cell.id == slot.cell_id,
            Cell.updated_at == slot.cell_version,
        )
    )
    shift = await db.scalar(
        select(Shift).where(
            Shift.organization_id == office.organization_id,
            Shift.office_id == office.id,
            Shift.id == slot.shift_id,
            Shift.status == "active",
        )
    )
    if not cell or not shift or slot.shift_id not in _slots(cell):
        raise ConflictError("Pilihan jadwal berubah.")
    if matrix._window(cell.work_date, shift, local_zone(office.timezone))[0] <= datetime.now(UTC):
        raise ConflictError("Shift sudah dimulai.")
    return cell.work_date, _label(shift)


async def _save(db, ctx, swap, request, *, recipients=()):
    await db.flush()
    await log_audit(
        db,
        ctx,
        action="shift_swap." + swap.status,
        resource_type="shift_swap",
        resource_id=swap.id,
        organization_id=swap.organization_id,
        after={"status": swap.status},
        request=request,
    )
    if recipients:
        users = await db.scalars(
            select(Employee.user_id).where(
                Employee.id.in_(recipients),
                Employee.organization_id == swap.organization_id,
                Employee.user_id.is_not(None),
                Employee.status == "active",
            )
        )
        for user in users:
            db.add(
                PolicyNotice(
                    organization_id=swap.organization_id,
                    user_id=user,
                    event=f"swap:{swap.id}:{swap.status}",
                    message=f"Periksa permintaan tukar shift pekan {swap.week_start:%d/%m/%Y} di Jadwal saya.",
                    email_pending=False,
                )
            )
    result = {"id": swap.id, "status": swap.status, "decision_note": swap.decision_note}
    await db.commit()
    return result


@router.post("")
async def propose(body: Proposal, request: Request, db: Database, ctx: Actor):
    person, office = await _self(db, ctx)
    day, label = await _slot(db, office, person, body)
    start = day - timedelta(days=day.weekday())
    week = await _lock(db, office, start)
    day, label = await _slot(db, office, person, body)
    peer = await db.scalar(
        _people(office).where(
            Employee.employee_number == body.peer_number,
            Employee.manager_id == person.manager_id,
            Employee.service_line == person.service_line,
            Employee.id != person.id,
        )
    )
    if not peer or not person.manager_id:
        raise ValidationError("Rekan satu tim tidak tersedia.")
    pending = await db.scalar(
        select(Swap.id).where(
            Swap.office_id == office.id,
            Swap.requester_id == person.id,
            Swap.week_start == start,
            Swap.week_version == week.updated_at,
            Swap.requester_date == day,
            Swap.requester_shift_id == body.shift_id,
            Swap.status.in_(("pending_peer", "pending_requester", "pending_supervisor")),
        )
    )
    if pending:
        raise ConflictError("Permintaan untuk shift ini masih diproses.")
    swap = Swap(
        organization_id=office.organization_id,
        office_id=office.id,
        week_start=start,
        week_version=week.updated_at,
        manager_id=person.manager_id,
        requester_id=person.id,
        peer_id=peer.id,
        requester_date=day,
        requester_shift_id=body.shift_id,
        requester_shift=label,
        reason=body.reason,
    )
    db.add(swap)
    return await _save(db, ctx, swap, request, recipients=[peer.id])


async def _items(db, ctx, office, start, person=None):
    matrix._require_monday(start)
    query = (
        select(Swap)
        .where(
            Swap.organization_id == office.organization_id,
            Swap.office_id == office.id,
            Swap.week_start == start,
        )
        .order_by(Swap.created_at.desc())
    )
    if person:
        query = query.where((Swap.requester_id == person.id) | (Swap.peer_id == person.id))
        scope = (
            _people(office)
            .where(
                Employee.manager_id == person.manager_id,
                Employee.service_line == person.service_line,
            )
            .subquery()
        )
    else:
        scope = matrix._employee_scope(ctx, office).subquery()
    items = list(
        await db.scalars(
            query.where(
                Swap.requester_id.in_(select(scope.c.id)), Swap.peer_id.in_(select(scope.c.id))
            )
        )
    )
    names = dict(
        (
            await db.execute(
                select(Employee.id, Employee.full_name).where(
                    Employee.organization_id == office.organization_id,
                    Employee.id.in_({pid for s in items for pid in (s.requester_id, s.peer_id)}),
                )
            )
        ).all()
    )
    return [
        {
            "id": s.id,
            "requester_name": names[s.requester_id],
            "peer_name": names[s.peer_id],
            "requester_date": s.requester_date,
            "peer_date": s.peer_date,
            "requester_shift": s.requester_shift,
            "peer_shift": s.peer_shift,
            "status": s.status,
            "reason": s.reason,
            "decision_note": s.decision_note,
            "can_decide": s.status == "pending_supervisor"
            and ctx.employee_id not in (s.requester_id, s.peer_id),
            "my_turn": person is not None
            and (
                (s.status == "pending_peer" and person.id == s.peer_id)
                or (s.status == "pending_requester" and person.id == s.requester_id)
            ),
        }
        for s in items
    ]


@router.get("")
async def team(office_id: UUID, week_start: date, db: Database, ctx: Actor):
    ctx.assert_read_only()
    office = await matrix._office_in_scope(db, ctx, office_id)
    return await _items(db, ctx, office, week_start)


@router.get("/me")
async def mine(week_start: date, db: Database, ctx: Actor):
    person, office = await _self(db, ctx)
    return await _items(db, ctx, office, week_start, person)


async def _validate(db, office, week, s):
    if week.updated_at != s.week_version:
        raise ConflictError("Versi jadwal sudah berubah.")
    a, b = s.requester_id, s.peer_id
    start, end = s.week_start, s.week_start + timedelta(days=6)
    scope_query = _people(office).where(
        Employee.id.in_([a, b]), Employee.manager_id == s.manager_id
    )
    people = list(
        await db.scalars(
            scope_query.order_by(Employee.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )
    if len(people) != 2 or people[0].service_line != people[1].service_line:
        raise ConflictError("Tim atau penempatan berubah.")
    scope = scope_query.subquery()
    if await db.scalar(
        select(ShiftExceptionRequest.id)
        .where(
            ShiftExceptionRequest.week_id == week.id,
            ShiftExceptionRequest.status == "pending",
            ShiftExceptionRequest.expected_updated_at == week.updated_at,
        )
        .limit(1)
    ):
        raise ConflictError("Jadwal menunggu persetujuan pengecualian.")
    saved = await matrix._saved_cells(db, office, scope, start, end, check_transfer=True)
    x, y = s.requester_date, s.peer_date
    if not y or not start <= y <= end or (x == y and s.requester_shift_id == s.peer_shift_id):
        raise ValidationError("Pilih dua shift berbeda pada pekan yang sama.")
    keys = {(a, x), (a, y), (b, x), (b, y)}
    if keys & matrix._draft_cells(week).keys():
        raise ConflictError("Ada revisi draf pada penugasan terkait.")
    if await db.scalar(
        select(RosterAssignment.id)
        .where(
            RosterAssignment.organization_id == office.organization_id,
            tuple_(RosterAssignment.employee_id, RosterAssignment.duty_date).in_(keys),
            RosterAssignment.status.notin_(("cancelled", "replaced")),
        )
        .limit(1)
    ):
        raise ConflictError("Tinjau penugasan roster terkait sebelum bertukar.")
    if await db.scalar(
        select(PatrolRouteAssignment.id)
        .where(
            PatrolRouteAssignment.organization_id == office.organization_id,
            tuple_(PatrolRouteAssignment.employee_id, PatrolRouteAssignment.duty_date).in_(keys),
        )
        .limit(1)
    ):
        raise ConflictError("Tinjau penugasan patroli terkait sebelum bertukar.")
    changed = {key: list(saved.get(key) or ()) for key in keys}
    for key, sid in (((a, x), s.requester_shift_id), ((b, y), s.peer_shift_id)):
        if sid not in changed[key]:
            raise ConflictError("Shift asal berubah.")
        changed[key].remove(sid)
    changed[b, x].append(s.requester_shift_id)
    changed[a, y].append(s.peer_shift_id)
    if any(len(vals) > 8 for vals in changed.values()):
        raise ConflictError("Maksimal delapan shift per hari.")
    changes = {key: tuple(vals) for key, vals in changed.items()}
    effective, templates, leave = await matrix._publication_cells(
        db, office, week, scope, changes, start, end
    )
    if keys & leave:
        raise ConflictError("Personel tidak tersedia pada tanggal tugas.")
    if (
        _label(templates[s.requester_shift_id]) != s.requester_shift
        or _label(templates[s.peer_shift_id]) != s.peer_shift
    ):
        raise ConflictError("Jam atau nama shift sudah berubah.")
    limit = office.weekly_scheduled_minutes_limit
    if limit and office.scheduling_policy.get("require_weekly_limit_approval"):
        for pid in (a, b):
            minutes = sum(
                matrix._paid_minutes(templates[sid])
                for key, ids in effective.items()
                if key[0] == pid and start <= key[1] <= end and key not in leave
                for sid in ids or ()
            )
            if minutes > limit:
                raise ConflictError("Jam mingguan memerlukan persetujuan terpisah.")
    return changes


async def _get(db, ctx, swap_id, status):
    swap = await db.scalar(
        select(Swap)
        .where(Swap.id == swap_id, Swap.organization_id == ctx.organization_id)
        .with_for_update()
    )
    if not swap:
        raise NotFoundError("Permintaan tidak ditemukan.")
    if swap.status != status:
        raise ConflictError("Tahap permintaan sudah berubah.")
    return swap


@router.post("/{swap_id}/reply")
async def reply(swap_id: UUID, body: Reply, request: Request, db: Database, ctx: Actor):
    person, office = await _self(db, ctx)
    swap = await db.scalar(
        select(Swap)
        .where(
            Swap.id == swap_id,
            Swap.organization_id == office.organization_id,
            Swap.office_id == office.id,
            ((Swap.peer_id == person.id) | (Swap.requester_id == person.id)),
        )
        .with_for_update()
    )
    if not swap:
        raise NotFoundError("Permintaan tidak ditemukan.")
    peer = person.id == swap.peer_id
    if swap.status != ("pending_peer" if peer else "pending_requester"):
        raise ConflictError("Tahap permintaan sudah berubah.")
    if not body.approve:
        swap.status = "rejected"
    else:
        if peer != bool(body.slot):
            raise ValidationError("Periksa pilihan shift rekan.")
        week = await _lock(db, office, swap.week_start)
        if peer:
            swap.peer_date, swap.peer_shift = await _slot(db, office, person, body.slot)
            swap.peer_shift_id = body.slot.shift_id
        try:
            await _validate(db, office, week, swap)
        except (ValidationError, ConflictError) as exc:
            swap.status = "invalidated"
            swap.decision_note = exc.detail
        else:
            swap.status = "pending_requester" if peer else "pending_supervisor"
    recipients = [swap.requester_id if peer else swap.peer_id]
    if swap.status == "pending_supervisor":
        recipients.append(swap.manager_id)
    return await _save(db, ctx, swap, request, recipients=recipients)


@router.post("/{swap_id}/review")
async def review(swap_id: UUID, body: Decision, request: Request, db: Database, ctx: Actor):
    ctx.assert_read_only()
    s = await _get(db, ctx, swap_id, "pending_supervisor")
    office = await matrix._office_in_scope(db, ctx, s.office_id)
    scope = matrix._employee_scope(ctx, office).subquery()
    people = {s.requester_id, s.peer_id}
    if (
        ctx.employee_id in people
        or set(await db.scalars(select(scope.c.id).where(scope.c.id.in_(people)))) != people
    ):
        raise ForbiddenError(
            "Kedua personel harus dalam lingkup Anda dan keputusan harus independen."
        )
    s.decision_note = body.note
    if not body.approve:
        s.status = "rejected"
    else:
        week = await _lock(db, office, s.week_start)
        try:
            changes = await _validate(db, office, week, s)
        except (ConflictError, ValidationError) as exc:
            s.status = "invalidated"
            s.decision_note = exc.detail
        else:
            now = datetime.now(UTC)
            rows = [
                {
                    "organization_id": s.organization_id,
                    "employee_id": person,
                    "work_date": day,
                    "shift_id": ids[0] if ids else None,
                    "additional_shift_ids": [str(sid) for sid in ids[1:]],
                    "updated_by": ctx.user.id,
                    "updated_at": now,
                }
                for (person, day), ids in changes.items()
            ]
            statement = insert(Cell).values(rows)
            await db.execute(
                statement.on_conflict_do_update(
                    index_elements=["employee_id", "work_date"],
                    set_={
                        key: statement.excluded[key]
                        for key in ("shift_id", "additional_shift_ids", "updated_by", "updated_at")
                    },
                )
            )
            week.published_at = week.updated_at = now
            week.patrol_draft_published_at = (
                now
                if await weekly_planning.has_active_patterns(db, office.id, s.week_start)
                else None
            )
            week.published_by = ctx.user.id
            s.status = "published"
            await notify_publication(db, office, changes, now)
    return await _save(db, ctx, s, request, recipients=[] if s.status == "published" else people)
