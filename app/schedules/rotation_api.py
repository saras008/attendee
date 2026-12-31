"""Generate a single week from an anchored rotation without changing published duties."""

from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import CompanyHoliday, Employee
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules.matrix_schemas import ShiftMatrixWeekRequest
from app.schedules.services import shift_matrix_service as matrix
from app.schedules.services.duty_constraints import Window, load_constraints
from app.services.audit_service import log_audit

router = APIRouter(prefix="/shift-matrix", tags=["Shift Matrix"])


class Rotation(ShiftMatrixWeekRequest):
    employee_ids: list[UUID] = Field(min_length=1, max_length=500)
    cycle: list[UUID | None] = Field(min_length=1, max_length=56)
    cycle_start: date
    expected_updated_at: datetime | None
    preview: bool = True
    preview_hash: str | None = Field(default=None, max_length=64)
    expected_filled: int | None = Field(default=None, ge=0, le=3500)


class PlannedCell(BaseModel):
    employee_id: UUID
    work_date: date
    shift_id: UUID | None


class RotationResult(BaseModel):
    filled: int
    skipped: int
    updated_at: datetime | None
    cells: list[PlannedCell]
    preview_hash: str


def _cycle(rules, cycle):
    zone = local_zone(rules.office.timezone)
    windows = []
    # Include two repetitions so a Sunday night cannot overlap the next cycle.
    for offset, sid in enumerate(cycle * 2):
        if sid is None:
            continue
        shift = rules.templates.get(sid)
        if not shift or shift.status != "active":
            raise ValidationError("Pilih template aktif lokasi untuk setiap hari rotasi.")
        day = date(2000, 1, 3) + timedelta(days=offset)
        first, last = matrix._window(day, shift, zone)
        windows.append(Window(day, rules.office.id, first, last, matrix._paid_minutes(shift), sid))
    if not windows:
        raise ValidationError("Pola rotasi harus memuat shift kerja.")
    rules.check_windows(windows, {w.day for w in windows})


@router.post("/rotation")
async def rotation(
    payload: Rotation,
    request: Request,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> RotationResult:
    ctx.assert_read_only()
    matrix._require_monday(payload.week_start)
    office = await matrix._office_in_scope(db, ctx, payload.office_id)
    if office.status != "active":
        raise ConflictError("Lokasi tidak aktif.")
    start = payload.week_start
    end = start + timedelta(days=6)
    if len(set(payload.employee_ids)) != len(payload.employee_ids):
        raise ValidationError("Personel dalam rotasi harus unik.")
    if payload.preview:
        week = await db.scalar(matrix._week_query(office, start))
        matrix._expect_version(payload, week)
    else:
        week = await matrix._lock_week(db, office, start, expected=payload)
    scope = (
        matrix._employee_scope(ctx, office).where(Employee.id.in_(payload.employee_ids)).subquery()
    )
    rules = await load_constraints(db, office, scope, start, end)
    if set(rules.people) != set(payload.employee_ids):
        raise ForbiddenError("Personel di luar lingkup rotasi.")
    _cycle(rules, payload.cycle)
    holidays = set(
        await db.scalars(
            select(CompanyHoliday.holiday_date).where(
                CompanyHoliday.organization_id == office.organization_id,
                CompanyHoliday.status == "active",
                CompanyHoliday.holiday_date.between(start, end),
            )
        )
    )
    changes = {}
    cells = []
    for person in payload.employee_ids:
        for offset in range(7):
            day = start + timedelta(days=offset)
            key = (person, day)
            if day in holidays or key in rules.leave or rules.cells.get(key) is not None:
                continue
            sid = payload.cycle[(day - payload.cycle_start).days % len(payload.cycle)]
            changes[key] = (sid,) if sid else ()
            cells.append(PlannedCell(employee_id=person, work_date=day, shift_id=sid))
    rules.validate(changes)
    digest = sha256(
        payload.model_dump_json(exclude={"preview", "preview_hash", "expected_filled"}).encode()
    )
    for cell in cells:
        digest.update(cell.model_dump_json().encode())
    version = digest.hexdigest()
    if not payload.preview:
        if payload.expected_filled != len(cells) or payload.preview_hash != version:
            raise ConflictError("Hasil rotasi berubah. Periksa pratinjau baru.")
        if not cells:
            raise ConflictError("Tidak ada sel kosong yang dapat diisi.")
        draft = {key: dict(days) for key, days in week.draft_cells.items()}
        for (person, day), ids in changes.items():
            draft.setdefault(str(person), {})[day.isoformat()] = matrix._encode(ids)
        week.draft_cells = draft
        week.updated_at = datetime.now(UTC)
        await log_audit(
            db,
            ctx,
            action="shift_matrix.rotation_generated",
            resource_type="shift_schedule_week",
            resource_id=week.id,
            organization_id=office.organization_id,
            request=request,
            after={
                "week_start": str(start),
                "cycle_start": str(payload.cycle_start),
                "cycle": payload.model_dump(mode="json")["cycle"],
                "filled": len(cells),
                "employees": len(payload.employee_ids),
            },
        )
        await db.flush()
    result = RotationResult(
        filled=len(cells),
        skipped=len(payload.employee_ids) * 7 - len(cells),
        updated_at=week.updated_at if week else None,
        cells=cells,
        preview_hash=version,
    )
    if not payload.preview:
        await db.commit()
    return result
