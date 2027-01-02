"""Immutable post policies, confirmations, logbook and report versions."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class SecurityEntry(Base):
    __tablename__ = "security_journal"
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        UniqueConstraint("office_id", "kind", "subject", "version", name="uq_security_version"),
        Index("ix_security_history", "office_id", "kind", "created_at"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    office_id: Mapped[UUID]
    organization_id: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(24))
    subject: Mapped[UUID]
    version: Mapped[int]
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    details: Mapped[dict] = mapped_column(JSON)
