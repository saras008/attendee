from datetime import datetime, timedelta, timezone

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import AuditLog


async def prune_old_audits(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.audit_retention_days)
    result = await db.execute(delete(AuditLog).where(AuditLog.created_at < cutoff))
    return {"deleted": int(result.rowcount or 0)}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await prune_old_audits(db)
        await db.commit()
    print(f"Audit retention cleanup: deleted={result['deleted']}")
