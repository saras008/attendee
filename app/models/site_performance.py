from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class WorkOutput(Base):
    __tablename__ = "work_outputs"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID]
    office_id: Mapped[UUID]
    contract_id: Mapped[UUID]
    duty_date: Mapped[date]
    task: Mapped[str]
    unit: Mapped[str]
    conditions: Mapped[str]
    members: Mapped[list] = mapped_column(JSON)
    target: Mapped[int]
    reported: Mapped[int | None]
    rejected: Mapped[int | None]
    submitted_by: Mapped[UUID | None]
    issue: Mapped[dict | None] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column(default=1)
    history: Mapped[list] = mapped_column(JSON, default=list)
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        ForeignKeyConstraint(["contract_id"], ["client_service_contracts.id"]),
        CheckConstraint(
            "target > 0 AND reported >= 0 AND (rejected IS NULL OR (reported IS NOT NULL AND rejected BETWEEN 0 AND reported))"
        ),
        Index("ix_work_output_day", "office_id", "duty_date", "contract_id"),
    )


class SiteEvaluation(Base):
    __tablename__ = "site_evaluations"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    organization_id: Mapped[UUID]
    office_id: Mapped[UUID]
    service_line: Mapped[str]
    kind: Mapped[str]
    effective: Mapped[date]
    values_json: Mapped[dict] = mapped_column(JSON)
    source: Mapped[str]
    actor_id: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (
        ForeignKeyConstraint(
            ["organization_id", "office_id"], ["offices.organization_id", "offices.id"]
        ),
        CheckConstraint("kind IN ('weights','measurement')"),
        UniqueConstraint(
            "office_id", "service_line", "kind", "effective", name="uq_site_evaluation"
        ),
    )
