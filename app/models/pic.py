"""Requests become scoped portal grants only after verification."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class PicRequest(Base):
    __tablename__ = "portal_pic_requests"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    contract_id: Mapped[UUID] = mapped_column(ForeignKey("client_service_contracts.id"))
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    reviewer_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    user_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    source_id: Mapped[UUID | None] = mapped_column(ForeignKey("portal_pic_requests.id"))
    target_id: Mapped[UUID | None] = mapped_column(ForeignKey("portal_pic_requests.id"))
    operation: Mapped[str]
    profile: Mapped[str]
    email: Mapped[str]
    full_name: Mapped[str]
    starts: Mapped[date]
    ends: Mapped[date | None]
    reason: Mapped[str]
    decision: Mapped[str | None]
    status: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        Index("ix_pic_contract", "contract_id", "status"),
        Index("ix_pic_user", "user_id"),
        Index("uq_pic_current", "user_id", unique=True, postgresql_where=text("status='approved'")),
    )
