import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.jobs.prune_audit_history import prune_old_audits
from app.jobs.prune_biometric_templates import prune_expired_templates
from app.jobs.scrub_location_evidence import scrub_old_locations
from app.models.entities import AttendanceRecord, AuditLog
from tests.conftest import engine


def test_audit_retention_deletes_only_old_rows(client, seed):
    now = datetime.now(timezone.utc)

    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(AuditLog(
                organization_id=seed["org"].id,
                action="retention.test",
                resource_type="test",
                created_at=now - timedelta(days=200),
            ))
            await db.commit()
            result = await prune_old_audits(db, now=now)
            await db.commit()
            return result

    assert asyncio.run(scenario())["deleted"] == 1


def test_location_retention_scrubs_old_coordinates(client, seed, employee):
    now = datetime.now(timezone.utc)

    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(AttendanceRecord(
                organization_id=seed["org"].id,
                employee_id=employee["employee_id"],
                office_id=employee["office_id"],
                attendance_type="check_in_out",
                status="completed",
                occurred_at=now - timedelta(days=200),
                idempotency_key="retention-location-test-1",
                latitude=-6.2,
                longitude=106.8,
                gps_accuracy=10,
                verification_metadata={},
            ))
            await db.commit()
            result = await scrub_old_locations(db, now=now)
            await db.commit()
            record = (
                await db.scalars(
                    select(AttendanceRecord).where(
                        AttendanceRecord.idempotency_key == "retention-location-test-1"
                    )
                )
            ).one()
            return result, record

    result, record = asyncio.run(scenario())
    assert result["records"] == 1
    assert record.latitude is None
    assert record.longitude is None
    assert record.gps_accuracy is None
    assert record.verification_metadata["location_scrubbed"] is True


def test_biometric_template_job_skips_when_feature_disabled(client, seed):
    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return await prune_expired_templates(db)

    assert asyncio.run(scenario())["skipped"] == 1
