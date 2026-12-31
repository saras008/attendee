"""Atomic edits of a bounded range of draft weeks, including inverse edits."""

from datetime import UTC, date, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.core.timezones import local_zone
from app.models.entities import Employee, Office, ShiftScheduleWeek
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules.services import shift_matrix_service as matrix
from app.services.audit_service import log_audit

router = APIRouter(prefix="/shift-matrix", tags=["Shift Matrix"])


class WeekVersion(BaseModel):
    week_start: date
    expected_updated_at: datetime | None


class Edit(BaseModel):
    employee_id: UUID
    work_date: date
    shift_ids: list[UUID] | None = Field(max_length=8)


class Batch(BaseModel):
    office_id: UUID
    weeks: list[WeekVersion] = Field(min_length=1, max_length=6)
    cells: list[Edit] = Field(min_length=1, max_length=5000)
    preview: bool


def monday(day):
    return day - timedelta(days=day.weekday())


@router.post("/batch")
async def edit_batch(
    payload: Batch,
    request: Request,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    office = await matrix._office_in_scope(db, ctx, payload.office_id)
    ctx.assert_read_only()
    starts = {item.week_start: item for item in payload.weeks}
    requested = {(item.employee_id, item.work_date): item.shift_ids for item in payload.cells}
    if (
        len(starts) != len(payload.weeks)
        or len(requested) != len(payload.cells)
        or set(starts) != {monday(day) for _, day in requested}
        or max(starts) - min(starts) > timedelta(weeks=5)
        or min(starts) <= date.min + timedelta(weeks=1)
        or max(starts) >= date.max - timedelta(weeks=1)
    ):
        raise ValidationError(
            "Pilih sel unik dan sertakan versi setiap minggu dalam rentang enam minggu."
        )
    office = await db.scalar(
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
    if not office:
        raise ConflictError("Lokasi tidak aktif.")
    weeks = {}
    for start, version in sorted(starts.items()):
        week = await db.scalar(matrix._week_query(office, start).with_for_update())
        matrix._expect_version(version, week)
        weeks[start] = week
    people = {person for person, _ in requested}
    scope = matrix._employee_scope(ctx, office).where(Employee.id.in_(people)).subquery()
    allowed = await db.scalars(
        select(Employee.id)
        .where(Employee.id.in_(select(scope.c.id)))
        .order_by(Employee.id)
        .with_for_update(read=True)
    )
    if people != set(allowed):
        raise NotFoundError("Petugas tidak tersedia dalam tim ini.")
    first, last = min(starts) - timedelta(days=1), max(starts) + timedelta(days=7)
    saved = await matrix._saved_cells(db, office, scope, first, last)
    current = saved.copy()
    neighbors = await db.scalars(
        select(ShiftScheduleWeek).where(
            ShiftScheduleWeek.organization_id == office.organization_id,
            ShiftScheduleWeek.office_id == office.id,
            ShiftScheduleWeek.week_start.between(monday(first), last),
        )
    )
    for neighbor in neighbors:
        current.update(
            {
                key: value
                for key, value in matrix._draft_cells(neighbor).items()
                if key[0] in people and first <= key[1] <= last
            }
        )
    ids = {sid for values in requested.values() for sid in values or ()}
    templates = await matrix._templates(db, office, current, ids)
    if any(sid not in templates or templates[sid].status != "active" for sid in ids):
        raise ValidationError("Template shift tidak aktif atau tidak tersedia di lokasi.")
    changes = {}
    before = []
    for key, values in requested.items():
        if values and len(values) != len(set(values)):
            raise ValidationError("Template tidak boleh berulang dalam satu sel.")
        chosen = (
            None
            if values is None
            else tuple(sorted(values, key=lambda sid: templates[sid].start_time))
        )
        if chosen != current.get(key):
            changes[key] = chosen
            before.append(Edit(employee_id=key[0], work_date=key[1], shift_ids=current.get(key)))
    if changes:
        matrix._validate_windows(current | changes, templates, local_zone(office.timezone))
        await matrix.validate_changes(db, office, scope, changes)
    if changes and not payload.preview:
        for start in sorted({monday(day) for _, day in changes}):
            week = weeks[start]
            if week is None:
                week = weeks[start] = await matrix._lock_week(
                    db, office, start, expected=starts[start]
                )
            draft = {person: dict(days) for person, days in week.draft_cells.items()}
            for (person, day), chosen in changes.items():
                if monday(day) != start:
                    continue
                key = str(person)
                if chosen == saved.get((person, day)):
                    if key in draft:
                        draft[key].pop(day.isoformat(), None)
                        if not draft[key]:
                            del draft[key]
                else:
                    draft.setdefault(key, {})[day.isoformat()] = matrix._encode(chosen)
            week.draft_cells = draft
            week.updated_at = datetime.now(UTC)
        await log_audit(
            db,
            ctx,
            action="shift_matrix.batch_updated",
            resource_type="shift_schedule_week",
            organization_id=office.organization_id,
            request=request,
            before={"cells": [item.model_dump(mode="json") for item in before]},
            after={
                "office_id": str(office.id),
                "cells": [
                    item.model_dump(mode="json")
                    for item in payload.cells
                    if (item.employee_id, item.work_date) in changes
                ],
            },
        )
    result = {
        "weeks": [
            {"week_start": start, "updated_at": week.updated_at if week else None}
            for start, week in weeks.items()
        ],
        "changed": len(changes),
        "before": before,
    }
    if not payload.preview:
        await db.commit()
    return result
