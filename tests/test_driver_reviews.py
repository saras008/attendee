import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, DriverTrip, ReportOvertimeRequest
from tests.conftest import engine, secondary_headers
from tests.test_driver_trips import fleet, TRIPS, ROUTE

MON = "/api/v1/driver/monitor"
MY = "/api/v1/driver/my-reviews"


def test_review_history_and_scope(client, seed, fleet):
    worker, boss, ids, proof, _ = fleet
    h = worker["headers"]
    other = secondary_headers(client, seed, email="outsider@example.com", roles=["supervisor"])
    assert client.get("/api/v1/auth/permissions", headers=boss).json()["permissions"]["driver.monitor"]
    assert not client.get("/api/v1/auth/permissions", headers=h).json()["permissions"]["driver.monitor"]
    assert client.get(MON, headers=h).status_code == 403
    assert client.get(MON, headers=other).json()["drivers"] == []
    assert client.get(MON, headers=boss).json()["drivers"][0]["status"] == "standby"
    key = client.post(TRIPS, headers=h, json=dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)).json()["id"]
    path = TRIPS + "/" + key
    row = client.get(MON, headers=boss).json()["drivers"][0]
    assert row["status"] == "driving" and row["last_location"]["at"]
    assert client.post(path+"/finish", headers=h, json=dict(proof, action="complete", km=190)).status_code == 200
    payload = dict(reason="Salah ketik", end_km=120, photo=proof["photo"])
    result = client.post(path+"/corrections", headers=h, json=payload)
    assert result.status_code == 201, result.text
    assert client.post(path+"/corrections", headers=h, json=payload).status_code == 409
    issue = client.get(MON, headers=boss).json()["issues"][0]
    assert issue["end_km"] == 190 and issue["correction"]["proposed"]["end_km"] == 120
    proof_url = "/api/v1/driver/corrections/"+result.json()["id"]+"/proof"
    assert client.get(proof_url, headers=other).status_code == 403
    assert client.get(proof_url, headers=boss).status_code == 200
    decision = dict(action="approve", note="Sesuai foto", correction_id=result.json()["id"])
    for user in (h, other):
        assert client.post(path+"/review", headers=user, json=decision).status_code == 403
    assert client.post(path+"/review", headers=boss, json=decision).status_code == 200
    assert client.post(path+"/review", headers=boss, json=decision).status_code == 409
    assert client.get(MY, headers=h).json()["trips"][0]["end_km"] == 120
    assert client.get(path+"/corrections", headers=h).json()[0]["decision"]["before"]["end_km"] == 190
    assert client.post(path+"/review", headers=boss, json=dict(action="approve", note="Sudah dikoreksi")).status_code == 200
    assert not client.get(MON, headers=boss).json()["issues"]

    async def verify():
        async with AsyncSession(engine) as db:
            trip = await db.get(DriverTrip, UUID(key))
            assert trip.end_km == 190 and trip.review["effective"]["end_km"] == 120
    asyncio.run(verify())


def test_driver_overtime_payroll(client, seed, fleet):
    worker, boss, _, _, record = fleet
    h = worker["headers"]
    hr = secondary_headers(client, seed, email="payroll@example.com", roles=["hr_admin"])
    path = "/api/v1/reports/overtime/" + record

    async def close():
        async with AsyncSession(engine) as db:
            row = await db.get(AttendanceRecord, UUID(record))
            row.actual_check_out = row.actual_check_in + timedelta(hours=9)
            row.actual_work_minutes = 540
            row.overtime_minutes = 60
            row.attendance_status = "present"
            row.assignment_review_required = False
            await db.commit()

    async def check(status, minutes):
        async with AsyncSession(engine) as db:
            item = await db.get(ReportOvertimeRequest, UUID(record))
            assert item.status == status and item.approved_minutes == minutes and item.verified_by
            assert item.verified_by != item.decided_by

    asyncio.run(close())
    assert client.get(MY, headers=h).json()["overtime"][0]["status"] == "available"
    def send(headers, action, minutes=50):
        return client.post(path, headers=headers, json=dict(action=action, minutes=minutes))
    assert send(h, "request", 61).status_code == 422
    assert send(h, "request").status_code == 200
    assert send(h, "verify").status_code == 403
    assert send(hr, "approve").status_code == 403
    assert client.get(MON, headers=boss).json()["overtime"][0]["action"] == "verify"
    res = send(boss, "verify")
    assert res.status_code == 200 and res.json()["status"] == "verified"
    asyncio.run(check("pending", None))

    def payroll():
        result = client.get("/api/v1/reports/attendance?include_detail=true", headers=hr).json()
        return next(e["payroll"] for e in result["detail"]["entries"] if e["record_id"] == record)
    assert payroll() is None
    assert send(boss, "approve").status_code == 403
    assert client.get(MON, headers=hr).json()["overtime"][0]["action"] == "approve"
    assert send(hr, "approve", 51).status_code == 422
    assert send(hr, "approve", 45).status_code == 200
    asyncio.run(check("approved", 45))
    assert payroll() == 45
    assert send(hr, "approve").status_code == 409

    async def correct():
        async with AsyncSession(engine) as db, db.begin():
            row = await db.get(AttendanceRecord, UUID(record))
            row.actual_check_out += timedelta(minutes=5)
            row.actual_work_minutes += 5

    asyncio.run(correct())
    assert payroll() is None
    assert send(h, "request").status_code == 200
    assert send(hr, "approve", 45).status_code == 403
    assert send(boss, "verify").status_code == 200
    assert send(hr, "approve", 40).status_code == 200
    assert payroll() == 40


def test_fallback_requires_different_hr(client, seed, fleet):
    from app.models.entities import Employee
    worker, boss, _, _, record = fleet
    first = secondary_headers(client, seed, email="firsthr@example.com", roles=["hr_admin"])
    second = secondary_headers(client, seed, email="secondhr@example.com", roles=["hr_admin"])
    async def setup():
        async with AsyncSession(engine) as db:
            person = await db.get(Employee, UUID(worker["employee_id"]))
            person.manager_id = None
            row = await db.get(AttendanceRecord, UUID(record))
            row.actual_check_out = row.actual_check_in + timedelta(hours=9)
            row.actual_work_minutes = 540
            row.overtime_minutes = 60
            row.attendance_status = "present"
            row.assignment_review_required = False
            await db.commit()
    asyncio.run(setup())
    path = "/api/v1/reports/overtime/" + record
    def send(user, action):
        return client.post(path, headers=user, json=dict(action=action, minutes=40))
    assert send(worker["headers"], "request").json()["route"] == "hr_fallback"
    assert send(boss, "verify").status_code == 403
    assert send(first, "verify").json()["route"] == "hr_fallback"
    assert send(first, "approve").status_code == 403
    assert send(second, "approve").status_code == 200


def test_placement_precedes_direct_manager(client, seed, fleet):
    from app.models.entities import Role, User, UserRole
    from sqlalchemy import select
    worker, boss, _, _, _ = fleet
    assigned = secondary_headers(client, seed, email="assigned@example.com", roles=["supervisor"])

    async def setup():
        async with AsyncSession(engine) as db:
            grant = await db.scalar(select(UserRole).join(User, User.id == UserRole.user_id)
                .join(Role, Role.id == UserRole.role_id).where(User.email=="assigned@example.com", Role.name=="supervisor"))
            grant.office_id = UUID(worker["office_id"])
            await db.commit()
    asyncio.run(setup())
    assert client.get(MON, headers=assigned).json()["drivers"] == []
    assert client.get(MON, headers=boss).json()["drivers"][0]["id"] == worker["employee_id"]

    async def assign_service():
        from app.models.entities import Employee

        async with AsyncSession(engine) as db:
            supervisor = await db.scalar(select(Employee).where(Employee.email == "assigned@example.com"))
            supervisor.service_line = "driver"
            await db.commit()

    asyncio.run(assign_service())
    assert not client.get(MON, headers=boss).json()["drivers"]
    assert client.get(MON, headers=assigned).json()["drivers"][0]["id"] == worker["employee_id"]


def test_driver_correction_respects_payroll_revision(client, seed, fleet):
    from app.models.period_closing import ReportPeriod

    worker, _, ids, proof, record = fleet
    headers = worker["headers"]
    started = client.post(
        TRIPS, headers=headers, json={**proof, "route": ROUTE, "vehicle_id": ids[0], "km": 100}
    )
    path = TRIPS + "/" + started.json()["id"]
    assert client.post(
        path + "/finish", headers=headers, json={**proof, "action": "complete", "km": 190}
    ).status_code == 200

    async def lock():
        async with AsyncSession(engine) as db:
            row = await db.get(AttendanceRecord, UUID(record))
            day = row.attendance_date
            db.add(ReportPeriod(
                organization_id=row.organization_id, kind="payroll", start=day, end=day,
                deadline=day, state="revision_requested", revision=1, history=[], snapshot={},
            ))
            await db.commit()

    asyncio.run(lock())
    response = client.post(
        path + "/corrections", headers=headers,
        json={"reason": "Koreksi", "end_km": 120, "photo": proof["photo"]},
    )
    assert response.status_code == 409 and "payroll" in response.text
    assert client.get(path + "/corrections", headers=headers).json() == []
