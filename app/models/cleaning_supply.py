from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class CleaningSupply(Base):
    __tablename__ = "cleaning_supplies"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID]
    office_id: Mapped[UUID]
    name: Mapped[str] = mapped_column(String(120))
    unit: Mapped[str] = mapped_column(String(24))
    stock: Mapped[int]
    minimum: Mapped[int]
    equipment: Mapped[bool]
    condition: Mapped[str] = mapped_column(String(20))
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        UniqueConstraint("office_id", "name"),
        UniqueConstraint("organization_id", "office_id", "id"),
        CheckConstraint("stock>=0 AND minimum>=0"),
    )


class CleaningSupplyEvent(Base):
    __tablename__ = "cleaning_supply_events"
    organization_id: Mapped[UUID]
    office_id: Mapped[UUID] = mapped_column(primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    supply_id: Mapped[UUID]
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(String(20))
    quantity: Mapped[int]
    balance: Mapped[int]
    note: Mapped[str | None] = mapped_column(String(400))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id", "supply_id"],
            [
                "cleaning_supplies.organization_id",
                "cleaning_supplies.office_id",
                "cleaning_supplies.id",
            ],
        ),
    )
