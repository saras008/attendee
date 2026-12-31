"""Compare schedules without saving candidate assignments, preferences or rates."""

from datetime import date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.entities import Employee
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.schedules.matrix_schemas import SchedulingPolicy, ShiftMatrixWeekRequest
from app.schedules.services import shift_matrix_service as matrix
from app.schedules.services.simulation import simulate

router = APIRouter(prefix="/shift-matrix", tags=["Shift Matrix"])


class Preference(BaseModel):
    employee_id: UUID
    shift_id: UUID | None = None
    off_weekday: int | None = Field(default=None, ge=0, le=6, strict=True)


class SimulationRequest(ShiftMatrixWeekRequest):
    expected_updated_at: datetime | None
    preferences: list[Preference] = Field(default_factory=list, max_length=500)
    overtime_rate: int | None = Field(default=None, ge=1, le=100_000_000, strict=True)


class Pick(BaseModel):
    employee_id: UUID
    employee_name: str
    reason: str
    alternative: str | None = None


class TargetDay(BaseModel):
    work_date: date
    shift_id: UUID
    shift_name: str
    destination_name: str | None
    required: int
    filled: int
    shortage: int
    reasons: list[str]
    picks: list[Pick]


class Scenario(BaseModel):
    name: str
    required: int
    filled: int
    shortage: int
    overtime_minutes: int | None
    estimated_cost: int | None
    bko: int
    conflicts: int
    rows: list[TargetDay]


class Comparison(BaseModel):
    scenarios: list[Scenario]


@router.post("/simulate", response_model=Comparison)
async def compare_schedules(
    payload: SimulationRequest,
    ctx: Annotated[TenantContext, Depends(get_tenant_context)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    ctx.assert_read_only()
    matrix._require_monday(payload.week_start)
    office = await matrix._office_in_scope(db, ctx, payload.office_id)
    if office.status != "active":
        raise ConflictError("Lokasi tidak aktif.")
    if payload.overtime_rate is not None and not matrix.can_decide_exceptions(ctx, office):
        raise ForbiddenError("Estimasi biaya hanya tersedia bagi HR yang berwenang.")
    week = await db.scalar(matrix._week_query(office, payload.week_start))
    matrix._expect_version(payload, week)
    scope = (
        matrix._employee_scope(ctx, office).where(Employee.employment_status == "active").subquery()
    )
    prefs = {p.employee_id: (p.shift_id, p.off_weekday) for p in payload.preferences}
    if prefs:
        allowed = set(await db.scalars(select(scope.c.id).where(scope.c.id.in_(prefs.keys()))))
        shifts = {s.id for s in await matrix._active_shifts(db, office)}
        if (
            len(prefs) != len(payload.preferences)
            or allowed != prefs.keys()
            or any(
                (sid is None and day is None) or (sid is not None and sid not in shifts)
                for sid, day in prefs.values()
            )
        ):
            raise ValidationError("Periksa personel, shift dan hari pada preferensi.")
    targets = SchedulingPolicy.model_validate(office.scheduling_policy).staffing_targets
    if not matrix._admin_scope(ctx):
        lead = await db.get(Employee, ctx.employee_id)
        targets = [t for t in targets if t.service_line == lead.service_line]
    result = await simulate(
        db, office, scope, payload.week_start, targets, prefs, payload.overtime_rate
    )
    comparison = Comparison.model_validate(result)
    if payload.overtime_rate is None:
        for scenario in comparison.scenarios:
            scenario.estimated_cost = None
    return comparison
