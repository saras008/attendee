from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ShiftSwap(Base):
    __tablename__ = "shift_swaps"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    office_id: Mapped[UUID] = mapped_column(ForeignKey("offices.id"))
    week_start: Mapped[date]
    week_version: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    manager_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    requester_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    peer_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    requester_date: Mapped[date]
    requester_shift_id: Mapped[UUID]
    requester_shift: Mapped[str] = mapped_column(String(200))
    peer_date: Mapped[date | None]
    peer_shift_id: Mapped[UUID | None]
    peer_shift: Mapped[str | None] = mapped_column(String(200))
    reason: Mapped[str] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(24), default="pending_peer")
    decision_note: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        Index("ix_shift_swaps_week", "office_id", "week_start"),
        CheckConstraint("requester_id <> peer_id", name="ck_swap_different_people"),
        CheckConstraint(
            "status IN ('pending_peer','pending_requester','pending_supervisor','rejected','invalidated','published')",
            name="ck_swap_status",
        ),
    )
