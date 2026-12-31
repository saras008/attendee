import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import DriverDuty, Employee, Organization
from tests.biometric_fixtures import frames_for
from tests.conftest import engine

DASH = "/api/v1/driver/dashboard"
BASE = "/api/v1/attendance"


async def configure(seed, worker, **changes):
    async with AsyncSession(engine) as db:
        org = await db.get(Organization, seed["org"].id)
        org.driver_enabled = True
        org.driver_settings = dict(version=1, overtime_minutes=30, work_mode="flexible", **changes)
        employee = await db.get(Employee, UUID(worker["employee_id"]))
        employee.service_line = "driver"
        await db.commit()


def submit(client, headers, action):
    response = client.post(BASE + "/sessions", headers=headers, json={"event_type": action})
    assert response.status_code == 201, response.text
    session = response.json()
    assert session["requires_gps_capture"] and session["policy"]["biometric_required"]
    now = datetime.now(timezone.utc).isoformat()
    body = dict(session_id=session["id"], session_token=session["session_token"],
                gps_captured_at=now, is_mock_location=False, device_timestamp=now,
                latitude=-6.3, longitude=106.7, gps_accuracy_meters=10, idempotency_key=str(uuid4()),
                biometric_evidence=dict(session_token=session["verification_session_token"],
                                        nonce=session["nonce"], challenge_response=session["challenge_type"],
                                        frames=frames_for(session["challenge_type"])))
    response = client.post(BASE + "/" + action.replace("_", "-"), headers=headers, json=body)
    assert response.status_code in (200, 201), response.text
    return response.json()


def test_driver_period(client, seed, enrolled_employee, monkeypatch):
    headers = enrolled_employee["headers"]
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    assert client.get(DASH, headers=headers).status_code == 403
    asyncio.run(configure(seed, enrolled_employee, unscheduled=False))
    assert client.get(DASH, headers=headers).json()["status"] == "blocked"
    assert client.post(BASE+"/sessions", headers=headers, json={"event_type":"check_in"}).status_code == 409
    asyncio.run(configure(seed, enrolled_employee, unscheduled=True))
    assert client.get(DASH, headers=headers).json()["action"] == "check_in"
    result = submit(client, headers, "check_in")
    data = client.get(DASH, headers=headers).json()
    assert data["status"] == "standby" and data["attendance_id"] == result["attendance_id"]
    assert data["automatic_assignment"] and data["break_action"] == "start"
    assert client.post(BASE+"/sessions", headers=headers, json={"event_type":"check_in"}).status_code == 409
    response = client.post(BASE+"/breaks/start", headers=headers,
                           json={"attendance_id": data["attendance_id"], "idempotency_key": str(uuid4())})
    assert response.status_code == 201, response.text
    data = client.get(DASH, headers=headers).json()
    assert data["breaks"][0]["start"] and data["breaks"][0]["end"] is None
    assert data["status"] == "break" and data["action"] is None
    assert client.post(BASE+"/sessions", headers=headers, json={"event_type":"check_out"}).status_code == 409
    assert client.post(BASE+"/breaks/end", headers=headers,
                       json={"break_id":data["break_id"], "idempotency_key":str(uuid4())}).status_code == 200
    submit(client, headers, "check_out")
    completed = client.get(DASH, headers=headers).json()
    assert completed["status"] == "completed" and completed["breaks"][0]["end"]

    async def count():
        async with AsyncSession(engine) as db:
            return await db.scalar(select(func.count()).select_from(DriverDuty))
    assert asyncio.run(count()) == 1


def test_automatic_break_frozen_across_midnight(client, seed, enrolled_employee, monkeypatch):
    from app.models.entities import AttendanceRecord
    headers = enrolled_employee["headers"]
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    asyncio.run(configure(seed, enrolled_employee, unscheduled=True, break_mode="automatic",
                          automatic_break_minutes=30, normal_minutes=420))
    result = submit(client, headers, "check_in")
    record_id = UUID(result["attendance_id"])

    async def advance_period():
        async with AsyncSession(engine) as db:
            record = await db.get(AttendanceRecord, record_id)
            assert record.target_work_minutes == 420
            record.actual_check_in -= timedelta(hours=8)
            record.attendance_date -= timedelta(days=1)
            org = await db.get(Organization, seed["org"].id)
            org.driver_settings = dict(org.driver_settings, version=2, break_mode="manual", unscheduled=False)
            await db.commit()
    asyncio.run(advance_period())
    day = client.get(DASH, headers=headers).json()
    assert day["break_mode"] == "automatic" and day["break_action"] is None
    assert day["status"] == "standby" and day["break_minutes"] == 30
    assert day["work_minutes"] == day["elapsed_minutes"] - 30
    assert client.post(BASE + "/breaks/start", headers=headers, json={
        "attendance_id": str(record_id), "idempotency_key":str(uuid4()),
    }).status_code == 409
    submit(client, headers, "check_out")

    async def verify():
        async with AsyncSession(engine) as db:
            record = await db.get(AttendanceRecord, record_id)
            assert record.applied_break_minutes == 30
            assert record.actual_work_minutes == int((record.actual_check_out - record.actual_check_in).total_seconds() // 60) - 30
            assert record.attendance_date.isoformat() == day["workday"]
    asyncio.run(verify())


def test_driver_day_off_precedes_unscheduled_permission(client, seed, employee, monkeypatch):
    from zoneinfo import ZoneInfo
    from app.models.entities import EmployeeDailyShift, Office

    asyncio.run(configure(seed, employee, unscheduled=True))
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)

    async def mark_off():
        async with AsyncSession(engine) as db:
            office = await db.get(Office, UUID(employee["office_id"]))
            db.add(EmployeeDailyShift(employee_id=UUID(employee["employee_id"]), organization_id=seed["org"].id,
                                      work_date=datetime.now(ZoneInfo(office.timezone)).date(), shift_id=None))
            await db.commit()
    asyncio.run(mark_off())
    resp = client.get(DASH, headers=employee["headers"])
    assert resp.json()["status"] == "blocked"
    assert "libur" in resp.json()["reason"]
    assert client.post(BASE+"/sessions", headers=employee["headers"], json={"event_type":"check_in"}).status_code == 409


def test_order_overtime_on_fixed_roster():
    from app.attendance.services.calculator import calculate, WorkWindow
    start = datetime(2026, 1, 5, 8, tzinfo=timezone.utc)
    end = start + timedelta(hours=10)
    window = WorkWindow(uuid4(), uuid4(), start.date(), "UTC", None, uuid4(), "fixed", True,
                        None, start, end, None, None, None, None, 0, 0, 0)
    rules = dict(driver_location={"mode": "free"}, driver_work_mode="order", driver_normal_minutes=480,
                 overtime_enabled=True, overtime_minimum_minutes=30)

    def minutes(**kwargs):
        return calculate(window, check_in=start, check_out=end, roster_assigned=True,
                         policy=rules, **kwargs).overtime_minutes

    assert minutes() == 120
    assert minutes(breaks=[(start, start + timedelta(hours=1))]) == 60
    assert minutes(prior_work_minutes=60) == 180
    rules["driver_work_mode"] = "fixed"
    assert minutes() == 0


def test_driver_settings_inherit_each_rule():
    from app.driver.policy import scoped_settings
    office, position = uuid4(), uuid4()
    settings = dict(overtime_minutes=30, normal_minutes=480, overrides=[
        dict(office_id=str(office), position_id=str(position), work_mode="order", offline=False),
        dict(office_id=str(office), normal_minutes=450, offline=True, overtime_minutes=45),
    ])
    attendance = dict(overtime_minimum_minutes=60, rule_sources={"overtime_minimum_minutes": {"scope": "position"}})
    assert scoped_settings(settings, office, position, attendance) == dict(
        overtime_minutes=60, normal_minutes=450, work_mode="order", offline=False)
    assert scoped_settings(settings, office, None)["overtime_minutes"] == 45
    assert scoped_settings(settings, uuid4(), position)["normal_minutes"] == 480
