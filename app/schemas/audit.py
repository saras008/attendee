from datetime import datetime
from uuid import UUID

from app.schemas.common import ORMModel


class AuditLogResponse(ORMModel):
    request_id: str | None = None
    category: str | None = None
    result: str | None = None
    id: UUID
    organization_id: UUID
    organization_name: str | None = None
    actor_id: UUID | None
    actor_name: str | None = None
    actor_email: str | None = None
    action: str
    resource_type: str
    resource_id: UUID | None
    resource_label: str | None = None
    before_data: dict | None
    after_data: dict | None
    ip_address: str | None
    reference_labels: dict[str, str] | None = None
    created_at: datetime
