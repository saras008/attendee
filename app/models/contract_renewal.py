from uuid import UUID

from sqlalchemy import JSON, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.entities import Base


class ContractRenewal(Base):
    __tablename__ = "contract_renewals"
    contract_id: Mapped[UUID] = mapped_column(
        ForeignKey("client_service_contracts.id"), primary_key=True
    )
    reminders: Mapped[list[int]] = mapped_column(JSON)
    settlement_days: Mapped[int]
    history: Mapped[list] = mapped_column(JSON)
