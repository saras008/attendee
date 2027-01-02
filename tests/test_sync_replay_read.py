"""The first replay lookup runs after the employee lock and before grant authorization."""

import asyncio
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.schemas import SyncBatchRequest
from app.attendance.services.sync_service import _batch_and_first_event
from app.models.entities import AttendanceEvent, AttendanceSyncBatch
from tests.conftest import engine


def test_batch_or_event_single_query_preserves_precedence_and_scope(seed, employee):
    async def exercise():
        org = seed["org"].id
        person = UUID(employee["employee_id"])
        now = datetime.now(UTC)
        payload = SyncBatchRequest.model_validate(
            {
                "batch_id": "batch-001",
                "items": [
                    {
                        "client_event_id": "client-01",
                        "idempotency_key": "legacy-key",
                        "session_id": uuid4(),
                        "session_token": "A" * 64,
                        "event_type": "check_in",
                        "device_timestamp": now,
                        "latitude": 0,
                        "longitude": 0,
                        "gps_accuracy_meters": 5,
                    }
                ],
            }
        )
        async with AsyncSession(engine) as db:
            statements = []
            connection = await db.connection()

            @event.listens_for(connection.sync_connection, "before_cursor_execute")
            def count(*_):
                statements.append(1)

            async def read(tenant=org, worker=person):
                await db.flush()
                statements.clear()
                result = await _batch_and_first_event(db, tenant, worker, payload)
                assert len(statements) == 1
                return result

            def submission(client_id, key):
                return AttendanceEvent(
                    organization_id=org,
                    employee_id=person,
                    event_type="check_in",
                    event_timestamp=now,
                    server_received_at=now,
                    geofence_status="inside",
                    client_event_id=client_id,
                    idempotency_key=key,
                )

            assert await read() == (None, None)
            legacy = submission(None, "legacy-key")
            db.add(legacy)
            assert await read() == (None, legacy)
            primary = submission("client-01", "other-key")
            db.add(primary)
            assert await read() == (None, primary)
            assert await read(tenant=seed["other"].id) == (None, None)
            assert await read(worker=uuid4()) == (None, None)
            batch = AttendanceSyncBatch(
                organization_id=org,
                employee_id=person,
                batch_id=payload.batch_id,
                received_at=now,
                processing_status="completed",
                item_count=1,
            )
            db.add(batch)
            assert await read() == (batch, None)
            assert await read(tenant=seed["other"].id) == (None, None)
            assert await read(worker=uuid4()) == (None, None)

    asyncio.run(exercise())
