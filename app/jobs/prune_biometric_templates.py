from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, or_, select, update

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import (
    BiometricProfile,
    BiometricTemplate,
    BiometricVerificationAttempt,
    FaceEnrollmentAttempt,
)
from app.services.privacy_holds import held, lock_holds


async def prune_expired_templates(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    await lock_holds(db)
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.biometric_template_retention_days)
    ids = list(
        (
            await db.scalars(
                select(BiometricTemplate.id).where(
                    ~held(BiometricTemplate.organization_id, BiometricTemplate.employee_id),
                    or_(
                        BiometricTemplate.created_at <= cutoff,
                        BiometricTemplate.expires_at <= now,
                    ),
                )
            )
        ).all()
    )
    if ids:
        await db.execute(
            update(BiometricProfile)
            .where(BiometricProfile.active_template_id.in_(ids))
            .values(active_template_id=None, enrollment_status="revoked", status="revoked")
        )
        await db.execute(delete(BiometricTemplate).where(BiometricTemplate.id.in_(ids)))
    cleared = 0
    for attempt, score in (
        (BiometricVerificationAttempt, BiometricVerificationAttempt.similarity_score),
        (FaceEnrollmentAttempt, FaceEnrollmentAttempt.quality_score),
    ):
        result = await db.execute(
            update(attempt)
            .where(
                attempt.created_at <= cutoff,
                ~held(attempt.organization_id, attempt.employee_id),
                or_(score.isnot(None), attempt.liveness_score.isnot(None)),
            )
            .values({score: None, attempt.liveness_score: None})
        )
        cleared += result.rowcount
    return {"scanned": len(ids), "deleted": len(ids), "skipped": 0, "scores_cleared": cleared}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await prune_expired_templates(db)
        await db.commit()
    print(f"Biometric template retention: scanned={result['scanned']} deleted={result['deleted']}")
