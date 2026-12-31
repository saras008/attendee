from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import AttendanceAuditLog, AuditLog, BiometricAuditLog, PrivacyCase
from app.services.privacy_holds import held, lock_holds


async def prune_old_audits(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.audit_retention_days)
    await lock_holds(db)
    # The mobile review queue is derived from audit rows. Keep open requests
    # until a corresponding resolution exists, even across a retention run.
    resolution = aliased(AuditLog)
    resolved = select(resolution.id).where(
        resolution.organization_id == AuditLog.organization_id,
        resolution.resource_type == "photo_request",
        resolution.resource_id == AuditLog.id,
    ).exists()
    ongoing = select(PrivacyCase.id).where(
        PrivacyCase.organization_id == AuditLog.organization_id,
        PrivacyCase.id == AuditLog.resource_id,
        PrivacyCase.state.in_(("pending", "held", "open", "review", "active")),
    ).exists()
    result = await db.execute(delete(AuditLog).where(
        AuditLog.created_at < cutoff,
        ~held(AuditLog.organization_id, actor=AuditLog.actor_id),
        ~held(AuditLog.organization_id, AuditLog.resource_id),
        or_(AuditLog.action != "photo.local.deletion_requested", resolved),
        or_(AuditLog.resource_type != "privacy_case", ~ongoing),
    ).execution_options(synchronize_session=False))
    deleted = int(result.rowcount or 0)
    for model in (AttendanceAuditLog, BiometricAuditLog):
        removed = await db.execute(delete(model).where(
            model.created_at < cutoff,
            ~held(model.organization_id, model.employee_id),
            ~held(model.organization_id, actor=model.actor_user_id),
        ).execution_options(synchronize_session=False))
        deleted += int(removed.rowcount or 0)
    return {"deleted": deleted}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await prune_old_audits(db)
        await db.commit()
    print(f"Audit retention cleanup: deleted={result['deleted']}")
