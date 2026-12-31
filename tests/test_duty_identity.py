import asyncio
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.schemas import VersionRules
from app.attendance.services import attendance_engine, session_service
from app.core.config import get_settings
from app.models.entities import (
    AttendancePolicyVersion,
    AttendanceRecord,
    RosterAssignment,
    RosterPost,
)
from tests.biometric_fixtures import make_frame
from tests.conftest import engine


def test_adjacent_duties_keep_distinct_records_and_original_workday(
    client, seed, employee, monkeypatch, tmp_path
):
    org = seed["org"].id
    office = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])
    start = datetime(2026, 5, 4, 14, tzinfo=ZoneInfo("Asia/Jakarta"))
    boundary = start + timedelta(hours=8)
    end = boundary + timedelta(hours=8)
    now = start
    monkeypatch.setattr(session_service, "utcnow", lambda: now)
    monkeypatch.setattr(attendance_engine, "utcnow", lambda: now)
    monkeypatch.setattr(get_settings(), "attendance_evidence_enabled", True)
    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(get_settings(), "attendance_evidence_storage_backend", "local")

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            post = RosterPost(organization_id=org, office_id=office, name="Gate", code="G")
            db.add(post)
            await db.flush()
            duties = [
                RosterAssignment(
                    organization_id=org,
                    employee_id=person,
                    office_id=office,
                    post_id=post.id,
                    planned_start=first,
                    planned_end=last,
                    duty_date=first.date(),
                )
                for first, last in ((start, boundary), (boundary, end))
            ]
            db.add_all(duties)
            db.add(
                AttendancePolicyVersion(
                    organization_id=org,
                    series_id=uuid4(),
                    name="GPS",
                    code="GPS",
                    version=1,
                    status="active",
                    approval_status="approved",
                    reason="Synthetic duty test",
                    effective_from=start.date(),
                    rules=VersionRules(
                        biometric_required=False, liveness_required=False
                    ).model_dump(),
                )
            )
            await db.commit()
            return [duty.id for duty in duties]

    first, second = asyncio.run(arrange())

    def submit(path, payload):
        response = client.post(
            "/api/v1/attendance/" + path, headers=employee["headers"], json=payload
        )
        assert response.status_code == 200, response.text
        return response.json()

    def record(event, duty):
        session = client.post(
            "/api/v1/attendance/sessions", headers=employee["headers"], json={"event_type": event}
        )
        assert session.status_code == 201, session.text
        body = session.json()
        assert body["policy"]["assignment_id"] == str(duty)
        assert body["policy"]["workday"] == start.date().isoformat()
        payload = {
            "session_id": body["id"],
            "session_token": body["session_token"],
            "idempotency_key": str(uuid4()),
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 10,
            "is_mock_location": False,
            "gps_captured_at": now.isoformat(),
            "device_timestamp": now.isoformat(),
            "selfie_frame": make_frame(40),
        }
        result = submit(event.replace("_", "-"), payload)
        return UUID(result["attendance_id"]), payload

    day_id, _ = record("check_in", first)
    now = boundary
    closed_id, previous_checkout = record("check_out", first)
    assert closed_id == day_id
    night_id, _ = record("check_in", second)
    assert night_id != day_id
    replay = submit("check-out", previous_checkout)
    assert replay["duplicate"] and replay["attendance_id"] == str(day_id)
    now = end
    assert record("check_out", second)[0] == night_id

    async def verify():
        async with AsyncSession(engine) as db:
            rows = (
                await db.execute(
                    select(
                        AttendanceRecord.id,
                        AttendanceRecord.roster_assignment_id,
                        AttendanceRecord.attendance_date,
                        AttendanceRecord.actual_check_in,
                        AttendanceRecord.actual_check_out,
                    )
                    .where(
                        AttendanceRecord.organization_id == org,
                        AttendanceRecord.employee_id == person,
                    )
                    .order_by(AttendanceRecord.actual_check_in)
                )
            ).all()
            assert rows == [
                (day_id, first, start.date(), start, boundary),
                (night_id, second, start.date(), boundary, end),
            ]

    asyncio.run(verify())
