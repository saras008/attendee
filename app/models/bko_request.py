from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class BkoRequest(Base):
    """Proposal and decision history retained independently of any active roster."""

    __tablename__ = "bko_requests"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    office_id: Mapped[UUID] = mapped_column(ForeignKey("offices.id"))
    origin_id: Mapped[UUID] = mapped_column(ForeignKey("offices.id"))
    requested_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSONB)
    assessment: Mapped[dict] = mapped_column(JSONB)
    history: Mapped[list[dict]] = mapped_column(JSONB, default=list, server_default="[]")
    status: Mapped[str] = mapped_column(String(20))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    bko_id: Mapped[UUID | None] = mapped_column(ForeignKey("bko_assignments.id"))
    __table_args__ = (UniqueConstraint("office_id", "idempotency_key"),)
