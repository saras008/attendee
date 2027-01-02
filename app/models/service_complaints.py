"""Contract-keyed complaint, append-only event history for every transition."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ServiceComplaint(Base):
    __tablename__ = "service_complaints"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID]
    company_id: Mapped[UUID]
    office_id: Mapped[UUID]
    contract_id: Mapped[UUID] = mapped_column(ForeignKey("client_service_contracts.id"))
    service_line: Mapped[str] = mapped_column(String(20))
    incident: Mapped[str] = mapped_column(String(80))
    category: Mapped[str] = mapped_column(String(30))
    priority: Mapped[str] = mapped_column(String(12))
    status: Mapped[str] = mapped_column(String(16))
    revision: Mapped[int]
    owner_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"))
    history: Mapped[list] = mapped_column(JSON)
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "company_id"],
            ["client_companies.organization_id", "client_companies.id"],
        ),
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        CheckConstraint("status IN ('open','assigned','verification','closed')"),
        UniqueConstraint("contract_id", "incident", name="uq_complaint_incident"),
        Index("ix_complaint_scope", "organization_id", "office_id", "opened_at"),
    )
