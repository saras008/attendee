from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.models.entities import Organization, PlacementChange
from app.permissions.context import TenantContext
from app.permissions.dependencies import get_tenant_context
from app.services import placement_service as service

router = APIRouter(prefix="/employees/{employee_id}/placements", tags=["Employees"])
Context = Annotated[TenantContext, Depends(get_tenant_context)]
Database = Annotated[AsyncSession, Depends(get_db)]


class Transfer(BaseModel, extra="forbid"):
    office_id: UUID
    effective_on: date
    preview: dict | None = None


@router.get("")
async def history(employee_id: UUID, ctx: Context, db: Database):
    person = await service.authorized(db, ctx, employee_id)
    org = await db.get(Organization, person.organization_id)
    rows = await db.scalars(
        service.timeline(person).order_by(
            PlacementChange.effective_at.desc(),
            PlacementChange.recorded_at.desc(),
            PlacementChange.id.desc(),
        )
    )
    result = []
    until = None
    for row in rows:
        result.append(
            {
                "id": row.id,
                "kind": row.kind,
                "state": row.state,
                "effective_at": row.effective_at,
                "effective_until": until if row.state == "applied" else None,
                "locations": row.locations,
                "target": row.impact.get("to"),
                "timezone": row.impact.get("timezone", org.timezone),
            }
        )
        if row.state == "applied":
            until = row.effective_at
    return result


@router.post("")
async def transfer(employee_id: UUID, body: Transfer, ctx: Context, db: Database):
    person = await service.authorized(db, ctx, employee_id)
    result = await service.schedule(db, ctx, person, body)
    await db.commit()
    return result


@router.delete("/{change_id}")
async def cancel(employee_id: UUID, change_id: UUID, ctx: Context, db: Database):
    person = await service.authorized(db, ctx, employee_id)
    row = await db.scalar(
        service.timeline(person)
        .where(PlacementChange.id == change_id, PlacementChange.state == "scheduled")
        .with_for_update(skip_locked=True)
    )
    if not row:
        raise ConflictError("Mutasi tidak tersedia untuk dibatalkan")
    row.state = "cancelled"
    await service.audit(db, row, ctx.user.id)
    await db.commit()
    return {"state": "cancelled"}
