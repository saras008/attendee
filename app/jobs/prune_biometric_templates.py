from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import BiometricTemplate


async def prune_expired_templates(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    if not settings.biometric_enabled:
        return {"scanned": 0, "deleted": 0, "skipped": 1}
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.biometric_template_retention_days)
    ids = list(
        (
            await db.scalars(
                select(BiometricTemplate.id).where(
                    or_(
                        BiometricTemplate.created_at < cutoff,
                        BiometricTemplate.expires_at < now,
                    )
                )
            )
        ).all()
    )
    if ids:
        await db.execute(delete(BiometricTemplate).where(BiometricTemplate.id.in_(ids)))
    return {"scanned": len(ids), "deleted": len(ids), "skipped": 0}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await prune_expired_templates(db)
        await db.commit()
    print(f"Biometric template retention: scanned={result['scanned']} deleted={result['deleted']}")
