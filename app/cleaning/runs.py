"""Each repetition is an independent assignment, with its own evidence and deadline."""

from datetime import timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cleaning import service
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import CleaningActivity, CleaningPackageMember, Office
from app.models.entities import CleaningAreaAssignment as Task
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.phase6.service_access import require_service
from app.services.audit_service import log_audit

router = APIRouter()
Actor = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]


class Schedule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    series: UUID
    minutes: int = Field(ge=1, le=1440)


async def editable(db, ctx, key):
    ctx.assert_read_only()
    initial, _, roster, *_ = await service._load_area_assignment(db, key)
    site = await require_service(db, ctx, initial.office_id, "cleaning")
    if not (
        service._can_manage_office(ctx, site.organization_id, site.id)
        or await service._supervises_assignment(db, ctx, initial, roster)
    ):
        raise ForbiddenError("Izin penjadwalan diperlukan.")
    await db.scalar(select(Office.id).where(Office.id == site.id).with_for_update())
    task = await db.get(Task, key, populate_existing=True, with_for_update=True)
    if (
        task.status != "active"
        or task.replaced_at
        or task.roster_assignment_id != roster.id
        or roster.status not in service.SCHEDULABLE_STATUSES
    ):
        raise ConflictError("Tugas berubah atau selesai.")
    return task


async def untouched(db, task):
    if await db.scalar(
        select(CleaningActivity.id).where(CleaningActivity.area_assignment_id == task.id).limit(1)
    ):
        raise ConflictError("Pelaksanaan sudah memiliki bukti.")


@router.post("/area-assignments/{key}/runs")
async def schedule(key: UUID, payload: Schedule, request: Request, ctx: Actor, db: Database):
    task = await editable(db, ctx, key)
    interval = timedelta(minutes=payload.minutes)
    if task.run_group:
        if (
            task.occurrence
            or task.run_group != payload.series
            or task.planned_end - task.planned_start != interval
        ):
            raise ConflictError("Jadwal sudah dibagi.")
        return {"series": task.run_group, "duplicate": True}
    await untouched(db, task)
    span = task.planned_end - task.planned_start
    if not interval < span <= interval * 48:
        raise ValidationError("Gunakan 2 hingga 48 pelaksanaan dalam satu jadwal.")
    end = task.planned_end
    task.planned_end = task.planned_start + interval
    task.run_group = payload.series
    members = list(await db.scalars(service.package_rosters(key)))
    start = task.planned_end
    count = 1
    while start < end:
        child = Task(
            organization_id=task.organization_id,
            office_id=task.office_id,
            cleaning_area_id=task.cleaning_area_id,
            roster_assignment_id=task.roster_assignment_id,
            occurrence=count,
            run_group=payload.series,
            rubric=task.rubric,
            planned_start=start,
            planned_end=min(end, start + interval),
            sequence=task.sequence,
            supervisor_employee_id=task.supervisor_employee_id,
            instruction_override=task.instruction_override,
            checklist_version=task.checklist_version,
            checklist_snapshot=task.checklist_snapshot,
            workers_required=task.workers_required,
            inspection_required=task.inspection_required,
            standard_rollout_id=task.standard_rollout_id,
            created_by=ctx.user.id,
        )
        db.add(child)
        await db.flush()
        db.add_all(
            [CleaningPackageMember(assignment_id=child.id, roster_id=member) for member in members]
        )
        count += 1
        start += interval
    await log_audit(
        db,
        ctx,
        action="cleaning.schedule_runs",
        resource_type="cleaning_area_assignment",
        resource_id=key,
        organization_id=task.organization_id,
        after={"count": count, "minutes": payload.minutes},
        request=request,
    )
    await db.commit()
    return {"series": payload.series, "duplicate": False}


class Rubric(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    minimum: int = Field(ge=1, le=100)
    weights: dict[str, int] = Field(max_length=100)
    critical: list[str] = Field(default_factory=list, max_length=100)


@router.put("/area-assignments/{key}/rubric")
async def configure(key: UUID, payload: Rubric, request: Request, ctx: Actor, db: Database):
    task = await editable(db, ctx, key)
    await untouched(db, task)
    prior = task.rubric or {}
    if prior.get("version", 0) != payload.version:
        raise ConflictError("Versi penilaian berubah. Muat ulang tugas.")
    codes = {i["code"] for i in task.checklist_snapshot}
    if (
        set(payload.weights) != codes
        or sum(payload.weights.values()) != 100
        or min(payload.weights.values()) <= 0
        or not set(payload.critical) <= codes
    ):
        raise ValidationError("Seluruh langkah harus berbobot positif dengan total 100.")
    task.rubric = {**payload.model_dump(), "version": payload.version + 1}
    task.inspection_required = True
    await log_audit(
        db,
        ctx,
        action="cleaning.rubric",
        resource_type="cleaning_area_assignment",
        resource_id=key,
        organization_id=task.organization_id,
        before=prior,
        after=task.rubric,
        request=request,
    )
    result = task.rubric
    await db.commit()
    return result
