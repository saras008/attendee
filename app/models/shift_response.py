from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ShiftResponse(Base):
    """A response belongs to one published cell version, even after its removal."""

    __tablename__ = "shift_responses"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    employee_id: Mapped[UUID] = mapped_column(ForeignKey("employees.id"))
    cell_id: Mapped[UUID]
    cell_version: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    shift_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(String(10))
    note: Mapped[str | None] = mapped_column(String(300))
    responded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        UniqueConstraint("cell_id", "cell_version", "shift_id", name="uq_shift_response_slot"),
        CheckConstraint(
            "status IN ('read','ready','issue','swap')", name="ck_shift_response_status"
        ),
    )
