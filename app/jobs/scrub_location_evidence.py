from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.models.entities import AttendanceEvent, AttendanceRecord


async def scrub_old_locations(db, *, now: datetime | None = None) -> dict[str, int]:
    settings = get_settings()
    now = now or datetime.now(timezone.utc)
    cutoff = now - timedelta(days=settings.location_retention_days)

    records = list(
        (
            await db.scalars(
                select(AttendanceRecord).where(
                    AttendanceRecord.occurred_at < cutoff,
                    AttendanceRecord.latitude.isnot(None),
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
                    AttendanceEvent.event_timestamp < cutoff,
                    AttendanceEvent.latitude.isnot(None),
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

    return {"records": len(records), "events": len(events)}


async def main() -> None:
    async with AsyncSessionLocal() as db:
        result = await scrub_old_locations(db)
        await db.commit()
    print(f"Location retention: records={result['records']} events={result['events']}")
