"""Immutable, aggregate-only operational checkpoints."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ShiftDigest(Base):
    __tablename__ = "shift_digests"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID]
    office_id: Mapped[UUID]
    duty_date: Mapped[date]
    service_line: Mapped[str] = mapped_column(String(50))
    shift_key: Mapped[str] = mapped_column(String(96))
    phase: Mapped[str] = mapped_column(String(8))
    timezone: Mapped[str] = mapped_column(String(60))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    metrics: Mapped[dict] = mapped_column(JSON)

    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        UniqueConstraint(
            "office_id",
            "duty_date",
            "service_line",
            "shift_key",
            "phase",
            name="uq_shift_checkpoint",
        ),
        CheckConstraint(
            "phase IN ('start','middle','end') AND starts_at < ends_at AND due_at BETWEEN starts_at AND ends_at AND due_at <= generated_at"
        ),
        Index("ix_digest_site_time", "office_id", "due_at"),
    )
