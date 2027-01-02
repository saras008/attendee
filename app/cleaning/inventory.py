"""Tenant-scoped material ledger and equipment condition log."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.cleaning.runs import Actor, Database
from app.cleaning.service import _can_manage_office
from app.core.exceptions import ConflictError, ForbiddenError, ValidationError
from app.models.cleaning_supply import CleaningSupply as Supply
from app.models.cleaning_supply import CleaningSupplyEvent as Event
from app.phase6.service_access import require_service
from app.services.audit_service import log_audit

router = APIRouter(prefix="/supplies")


class Stock(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    unit: str = Field(min_length=1, max_length=24)
    equipment: bool = False
    minimum: int = Field(ge=0, le=1000000000)
    stock: int = Field(ge=0, le=1000000000)


class Movement(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    supply_id: UUID
    key: UUID
    action: Literal["use", "refill", "request", "damaged", "maintenance", "ready", "replaced"]
    quantity: int = Field(ge=0, le=1000000000)
    note: str | None = Field(default=None, max_length=400)


def manage(ctx, office):
    ctx.assert_read_only()
    if not _can_manage_office(ctx, office.organization_id, office.id):
        raise ForbiddenError("Hak pengelola persediaan diperlukan.")


@router.get("/{office_id}")
async def inventory(office_id: UUID, ctx: Actor, db: Database):
    office = await require_service(db, ctx, office_id, "cleaning")
    items = await db.scalars(
        select(Supply)
        .where(Supply.office_id == office.id, Supply.organization_id == office.organization_id)
        .order_by(Supply.name)
    )
    events = await db.execute(
        select(
            Supply.name, Event.action, Event.quantity, Event.balance, Event.note, Event.created_at
        )
        .join(Supply, Supply.id == Event.supply_id)
        .where(Event.office_id == office.id, Event.organization_id == office.organization_id)
        .order_by(Event.created_at.desc())
        .limit(30)
    )
    return {
        "items": [
            {
                "id": row.id,
                "name": row.name,
                "unit": row.unit,
                "equipment": row.equipment,
                "stock": row.stock,
                "minimum": row.minimum,
                "condition": row.condition,
                "low": not row.equipment and row.stock <= row.minimum,
            }
            for row in items
        ],
        "events": events.mappings().all(),
    }


@router.post("/{office_id}")
async def register(office_id: UUID, payload: Stock, request: Request, ctx: Actor, db: Database):
    office = await require_service(db, ctx, office_id, "cleaning")
    manage(ctx, office)
    key = await db.scalar(
        insert(Supply)
        .values(
            organization_id=office.organization_id,
            office_id=office_id,
            condition="ready",
            **payload.model_dump(),
        )
        .on_conflict_do_nothing()
        .returning(Supply.id)
    )
    if not key:
        raise ConflictError("Nama sudah terdaftar di lokasi ini.")
    await log_audit(
        db,
        ctx,
        action="cleaning.supply_create",
        resource_type="cleaning_supply",
        resource_id=key,
        organization_id=office.organization_id,
        after=payload.model_dump(),
        request=request,
    )
    await db.commit()
    return {"id": key}


@router.post("/{office_id}/events")
async def record(office_id: UUID, payload: Movement, request: Request, ctx: Actor, db: Database):
    office = await require_service(db, ctx, office_id, "cleaning")
    manage(ctx, office)
    row = await db.scalar(
        select(Supply)
        .where(
            Supply.id == payload.supply_id,
            Supply.office_id == office.id,
            Supply.organization_id == office.organization_id,
        )
        .with_for_update()
    )
    if row is None:
        raise ForbiddenError("Barang tidak tersedia untuk lokasi ini.")
    action, qty = payload.action, payload.quantity
    if row.equipment != (action not in {"use", "refill", "request"}) or (qty == 0) != row.equipment:
        raise ValidationError("Jenis atau jumlah perubahan tidak sesuai barang.")
    next_stock = row.stock + (qty if action == "refill" else -qty if action == "use" else 0)
    values = {
        **payload.model_dump(),
        "actor_id": ctx.user.id,
        "organization_id": office.organization_id,
        "office_id": office.id,
    }
    inserted = await db.scalar(
        insert(Event)
        .values(**values, balance=next_stock)
        .on_conflict_do_nothing()
        .returning(Event.key)
    )
    if not inserted:
        prior = await db.get(Event, (office.id, payload.key))
        if not prior or any(getattr(prior, k) != v for k, v in values.items()):
            raise ConflictError("Kunci pengiriman sudah digunakan.")
        return {"balance": prior.balance, "duplicate": True}
    if not 0 <= next_stock <= 1000000000:
        raise ConflictError("Saldo tidak mencukupi atau melebihi batas.")
    row.stock = next_stock
    if row.equipment:
        row.condition = "ready" if action == "replaced" else action
    await log_audit(
        db,
        ctx,
        action="cleaning.supply_event",
        resource_type="cleaning_supply",
        resource_id=row.id,
        organization_id=office.organization_id,
        after={"action": action, "quantity": qty, "balance": next_stock},
        request=request,
    )
    await db.commit()
    return {"balance": next_stock, "duplicate": False}
