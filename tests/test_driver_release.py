"""Release acceptance across attendance, trips, breaks, dashboard and reporting."""
import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceBreak, AttendanceRecord, DriverTrip, Employee
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_driver_mobile import BASE, DASH, submit
from tests.test_driver_trips import fleet, TRIPS, ROUTE


def test_driver_full_shift(client, seed, fleet):
    worker, boss, vehicles, proof, record_id = fleet
    headers = worker["headers"]

    def post(path, **payload):
        result = client.post(path, headers=headers, json=payload)
        assert result.status_code in (200, 201), result.text
        return result.json()

    trip_id = post(TRIPS, **proof, route=ROUTE, vehicle_id=vehicles[0], km=100)["id"]
    for action in ("wait", "resume"):
        post(f"{TRIPS}/{trip_id}/events", point=proof["point"], action=action)
    post(f"{TRIPS}/{trip_id}/finish", **proof, action="complete", km=132)
    post(BASE+"/breaks/start", attendance_id=record_id, idempotency_key=str(uuid4()))
    pause_id = client.get(DASH, headers=headers).json()["break_id"]
    post(BASE+"/breaks/end", break_id=pause_id, idempotency_key=str(uuid4()))

    async def simulate_elapsed_time():
        # Advance the synthetic shift before checkout. Leave all calculated totals to the API.
        async with AsyncSession(engine, expire_on_commit=False) as db:
            record = await db.get(AttendanceRecord, UUID(record_id))
            trip = await db.get(DriverTrip, UUID(trip_id))
            pause = await db.get(AttendanceBreak, UUID(pause_id))
            start = datetime.now(timezone.utc) - timedelta(hours=10)
            record.actual_check_in = start
            record.policy_snapshot = dict(record.policy_snapshot, overtime_enabled=True)
            trip.started_at, trip.ended_at = start+timedelta(hours=1), start+timedelta(hours=6)
            trip.events = [dict(event, at=(start+timedelta(hours=offset)).isoformat())
                           for event, offset in zip(trip.events, (1, 2, 5, 6), strict=True)]
            pause.started_at, pause.ended_at = trip.ended_at, trip.ended_at+timedelta(hours=1)
            pause.duration_minutes = 60
            await db.commit()
            return record.attendance_date

    day = asyncio.run(simulate_elapsed_time())
    submit(client, headers, "check_out")
    dashboard = client.get(DASH, headers=headers).json()
    assert dashboard["status"] == "completed"
    assert [dashboard[k] for k in ("elapsed_minutes", "break_minutes", "work_minutes",
                                    "driving_minutes", "waiting_minutes", "standby_minutes")] == [
        600, 60, 540, 120, 180, 240]
    params = {"start": day, "end": day, "employee_id": worker["employee_id"]}
    url = "/api/v1/driver/reports/"
    assert client.get(url+"productivity", headers=boss, params=params).json()["rows"][0][3:] == [1, 120, 180, 240]
    assert client.get(url+"distance", headers=boss, params=params).json()["totals"]["Jarak (km)"] == 32

    async def overtime():
        async with AsyncSession(engine) as db:
            return (await db.get(AttendanceRecord, UUID(record_id))).overtime_minutes

    assert asyncio.run(overtime()) == 60
    other = secondary_headers(client, seed, email="other8@example.com", roles=["hr_admin"],
                              organization_id=seed["other"].id)
    for fmt in ("json", "xlsx", "pdf"):
        assert client.get(url+"logbook", headers=other, params=dict(params, fmt=fmt)).status_code == 403
    activation = f"/api/v1/driver/organizations/{seed['other'].id}/activation"
    assert client.put(activation, headers=auth_headers(client)).status_code == 200
    result = client.get(url+"logbook", headers=other, params=params)
    assert result.status_code == 200 and not result.json()["rows"]
    assert worker["employee_id"] not in result.text


@pytest.mark.parametrize("line", ["security", "cleaning", "manpower"])
def test_existing_attendance_with_driver_enabled(client, seed, enrolled_employee, line):
    admin = auth_headers(client)
    worker = enrolled_employee
    activation = f"/api/v1/driver/organizations/{seed['org'].id}/activation"
    assert client.put(activation, headers=admin).status_code == 200

    async def prepare():
        async with AsyncSession(engine) as db:
            person = await db.get(Employee, UUID(worker["employee_id"]))
            person.service_line = line
            await db.commit()

    asyncio.run(prepare())
    headers = worker["headers"]
    assert client.get(DASH, headers=headers).status_code == 403
    ids = set()
    for event in ("check_in", "check_out"):
        created = client.post(BASE+"/sessions", json={"event_type": event}, headers=headers)
        assert created.status_code == 201, created.text
        session = created.json()
        assert not (session["policy"] or {}).get("driver_location")
        payload = dict(session_id=session["id"], session_token=session["session_token"],
                       latitude=-6.2, longitude=106.8, gps_accuracy_meters=10,
                       device_timestamp=datetime.now(timezone.utc).isoformat(), idempotency_key=str(uuid4()))
        response = client.post(BASE+"/"+event.replace("_", "-"), json=payload, headers=headers)
        assert response.status_code in (200, 201), response.text
        data = response.json()
        assert data["attendance_status"] != "rejected"
        ids.add(data["attendance_id"])
        # The fixture has no schedule. Existing services must retain their review gate.
        if data["attendance_status"] == "pending_review":
            reviewed = client.post(f"{BASE}/records/{data['attendance_id']}/review",
                                   headers=admin, json={"decision": "approve", "comments": "Uji layanan lama"})
            assert reviewed.status_code == 200, reviewed.text
    assert len(ids) == 1
    for service, count in ((line, 1), ("driver", 0)):
        result = client.get(BASE+"/records", headers=admin, params={"service_line": service})
        assert result.json()["total"] == count
