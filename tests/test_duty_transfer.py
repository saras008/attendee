import asyncio
from datetime import datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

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
from app.services import placement_service
from tests.biometric_fixtures import make_frame
from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers, engine


def test_overnight_duty_survives_transfer_after_open_attendance_review(
    client, seed, employee, monkeypatch, tmp_path
):
    org = seed["org"].id
    office = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])
    start = datetime(2031, 3, 31, 23, tzinfo=ZoneInfo("Asia/Jakarta"))
    end = start + timedelta(hours=7)
    now = start
    monkeypatch.setattr(placement_service, "utcnow", lambda: now)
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
            duty = RosterAssignment(
                organization_id=org,
                employee_id=person,
                office_id=office,
                post_id=post.id,
                planned_start=start,
                planned_end=end,
                duty_date=start.date(),
            )
            db.add(duty)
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
            return duty.id

    assignment = asyncio.run(arrange())

    def submit(path, payload):
        response = client.post(
            "/api/v1/attendance/" + path, headers=employee["headers"], json=payload
        )
        assert response.status_code == 200, response.text
        return response.json()

    def record(event):
        session = client.post(
            "/api/v1/attendance/sessions", headers=employee["headers"], json={"event_type": event}
        )
        assert session.status_code == 201, session.text
        body = session.json()
        assert body["policy"]["assignment_id"] == str(assignment)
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
        return result["attendance_id"]

    admin = auth_headers(client)
    destination = client.post(
        f"/api/v1/offices?organization_id={org}",
        headers=admin,
        json={
            **OFFICE_FIXTURE_PAYLOAD,
            "name": "Timur",
            "code": "EAST",
            "timezone": "Asia/Jayapura",
        },
    )
    assert destination.status_code == 201, destination.text
    target = destination.json()["id"]
    person_path = f"/api/v1/employees/{person}"
    path = person_path + "/placements"

    def transfer(expected_open):
        data = {"office_id": target, "effective_on": end.date().isoformat()}
        preview = client.post(path, headers=admin, json=data)
        assert preview.status_code == 200, preview.text
        assert preview.json()["open"] == expected_open
        change = client.post(path, headers=admin, json={**data, "preview": preview.json()})
        assert change.status_code == 200, change.text
        return change.json()

    record_id = record("check_in")
    scheduled = transfer(1)
    assert scheduled["state"] == "scheduled"
    now = start + timedelta(hours=1)

    async def run_due():
        async with AsyncSession(engine) as db, db.begin():
            await placement_service.execute_due(db, UUID(scheduled["id"]), now)

    asyncio.run(run_due())
    assert client.get(path, headers=admin).json()[0]["state"] == "review"
    now = end
    assert record("check_out") == record_id
    assert transfer(0)["state"] == "applied"
    assert client.get(person_path + "/offices", headers=admin).json()[0]["office_id"] == target

    detail = client.get(f"/api/v1/attendance/records/{record_id}", headers=admin)
    assert detail.status_code == 200, detail.text
    row = detail.json()
    assert row["office_id"] == str(office)
    assert row["attendance_date"] == start.date().isoformat()
    assert row["roster_assignment_id"] == str(assignment)

    async def verify():
        async with AsyncSession(engine) as db:
            original = await db.get(AttendanceRecord, UUID(record_id))
            assert (original.actual_check_in, original.actual_check_out) == (start, end)

    asyncio.run(verify())
