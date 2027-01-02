"""Effective service-contract versions. The contract remains the stable reference."""

from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import JSON, DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ContractTerm(Base):
    __tablename__ = "contract_terms"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    contract_id: Mapped[UUID] = mapped_column(ForeignKey("client_service_contracts.id"))
    version: Mapped[int]
    effective: Mapped[date]
    operation: Mapped[str]
    status: Mapped[str]
    details: Mapped[dict] = mapped_column(JSON)
    author_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    reviewer_id: Mapped[UUID | None]
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decision_note: Mapped[str | None]
    __table_args__ = (UniqueConstraint("contract_id", "version", name="uq_contract_term_version"),)
