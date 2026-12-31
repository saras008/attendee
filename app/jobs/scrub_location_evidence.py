from datetime import datetime, timedelta, timezone

from sqlalchemy import or_, select, update

from app.services.privacy_holds import held, lock_holds
from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import AttendanceEvent, AttendanceEvidenceArtifact, AttendanceRecord


async def scrub_old_locations(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    await lock_holds(db)
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.location_retention_days)

    records = list(
        (
            await db.scalars(
                select(AttendanceRecord).where(
                    ~held(AttendanceRecord.organization_id, AttendanceRecord.employee_id),
                    AttendanceRecord.occurred_at < cutoff,
                    or_(AttendanceRecord.latitude.isnot(None), AttendanceRecord.longitude.isnot(None),
                        AttendanceRecord.gps_accuracy.isnot(None)),
                )
            )
        ).all()
    )
    for record in records:
        metadata = dict(record.verification_metadata or {})
        metadata["location_scrubbed"] = True
        record.verification_metadata = metadata
        record.latitude = None
        record.longitude = None
        record.gps_accuracy = None

    events = list(
        (
            await db.scalars(
                select(AttendanceEvent).where(
                    ~held(AttendanceEvent.organization_id, AttendanceEvent.employee_id),
                    AttendanceEvent.event_timestamp < cutoff,
                    or_(AttendanceEvent.latitude.isnot(None), AttendanceEvent.longitude.isnot(None),
                        AttendanceEvent.gps_accuracy_meters.isnot(None)),
                )
            )
        ).all()
    )
    for event in events:
        result = dict(event.geofence_result or {})
        result["location_scrubbed"] = True
        event.geofence_result = result
        event.latitude = None
        event.longitude = None
        event.gps_accuracy_meters = None

    artifact = AttendanceEvidenceArtifact
    cleared = await db.execute(update(artifact).where(
        ~held(artifact.organization_id, artifact.employee_id), artifact.captured_at < cutoff,
        or_(artifact.latitude.isnot(None), artifact.longitude.isnot(None), artifact.gps_accuracy_meters.isnot(None)),
    ).values(latitude=None, longitude=None, gps_accuracy_meters=None))
    return {"records": len(records), "events": len(events), "artifacts": cleared.rowcount}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await scrub_old_locations(db)
        await db.commit()
    print(f"Location retention: records={result['records']} events={result['events']}")
