from datetime import date
from uuid import UUID, uuid4

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ReportPeriod(Base):
    __tablename__ = "report_periods"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID] = mapped_column(ForeignKey("organizations.id"))
    contract_id: Mapped[UUID | None] = mapped_column(ForeignKey("client_service_contracts.id"))
    kind: Mapped[str]
    start: Mapped[date]
    end: Mapped[date]
    deadline: Mapped[date]
    state: Mapped[str]
    revision: Mapped[int]
    history: Mapped[list] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON, deferred=True)
    __table_args__ = (
        CheckConstraint('start <= "end" AND "end" <= deadline AND revision > 0'),
        CheckConstraint(
            "(kind='payroll' AND contract_id IS NULL) OR (kind='billing' AND contract_id IS NOT NULL)"
        ),
        Index("ix_period_scope", "organization_id", "kind", "contract_id", "state", "start", "end"),
    )
