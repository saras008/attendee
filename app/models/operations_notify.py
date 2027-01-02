from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKeyConstraint, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class OperationsChannel(Base):
    __tablename__ = "operations_channels"
    office_id: Mapped[UUID] = mapped_column(primary_key=True)
    organization_id: Mapped[UUID]
    channel: Mapped[str] = mapped_column(String(10), primary_key=True)
    enabled: Mapped[bool]
    recipients: Mapped[list[str]] = mapped_column(JSON)
    version: Mapped[int]
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
    )


class OperationsDelivery(Base):
    __tablename__ = "operations_deliveries"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    office_id: Mapped[UUID]
    organization_id: Mapped[UUID]
    recipient: Mapped[UUID]
    kind: Mapped[str] = mapped_column(String(10))
    resource_id: Mapped[UUID]
    occurrence: Mapped[str] = mapped_column(String(128))
    urgent: Mapped[bool]
    channel: Mapped[str] = mapped_column(String(10))
    state: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(String(30))
    attempts: Mapped[int] = mapped_column(default=0)
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    rule_version: Mapped[int | None]
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        ForeignKeyConstraint(
            ["organization_id", "recipient"], ["users.organization_id", "users.id"]
        ),
        UniqueConstraint("office_id", "kind", "resource_id", "occurrence", "recipient", "channel"),
        Index("ix_operations_queue", "state", "due"),
        Index("ix_operations_feed", "office_id", "recipient", "created_at"),
    )
