from tests.conftest import auth_headers, secondary_headers


def test_driver_activation_and_employee_scope(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="driverhr@example.com", roles=["hr_admin"])
    org = seed["org"].id
    other = seed["other"].id
    url = f"/api/v1/driver/organizations/{org}"
    listing = "/api/v1/driver/organizations"
    response = client.get(listing, headers=admin)
    assert response.status_code == 200, response.text
    assert {row["id"]: row["driver_enabled"] for row in response.json()} == {
        str(org): False, str(other): False,
    }
    assert client.get(listing, headers=hr).json() == []
    endpoint = f"/api/v1/employees?organization_id={org}"
    payload = {"employee_number": "DRV01", "full_name": "Test Driver", "service_line": "driver"}
    assert client.get(url, headers=hr).json() == {"enabled": False}
    assert client.post(endpoint, headers=hr, json=payload).status_code == 403
    assert client.put(url + "/activation", headers=hr).status_code == 403
    for _ in range(2):
        assert client.put(url + "/activation", headers=admin).json() == {"enabled": True}
    assert client.get(listing, headers=hr).json() == [
        {"id": str(org), "name": seed["org"].name, "driver_enabled": True}
    ]
    assert client.get(f"/api/v1/driver/organizations/{other}", headers=hr).status_code == 403
    assert client.get(f"/api/v1/driver/organizations/{other}", headers=admin).json() == {"enabled": False}
    response = client.post(endpoint, headers=hr, json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["service_line"] == "driver"
    assert client.post(f"/api/v1/employees?organization_id={other}", headers=admin, json=payload).status_code == 403


def test_driver_location_modes():
    from app.driver.policy import LocationRule, apply_location

    for mode, expected in {
        "pool": (True, True), "combined": (True, False),
        "custom": (True, True), "free": (False, False),
    }.items():
        coords = {"latitude": -6, "longitude": 106} if mode == "custom" else {}
        rule = LocationRule(mode=mode, **coords)
        for checkout in (False, True):
            rules = {"biometric_required": False}
            apply_location(rules, rule, checkout=checkout)
            assert rules["biometric_required"]
            assert rules["geofence_required"] == expected[checkout]


def test_transfer_preview_and_open_shift(client, seed, employee):
    import asyncio
    from datetime import datetime, timedelta, timezone
    from uuid import UUID
    from zoneinfo import ZoneInfo

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.driver.transfers import apply_due
    from app.models.entities import AttendanceRecord, DriverTransfer, Employee, Organization
    from tests.conftest import engine

    admin = auth_headers(client)
    org_id = seed["org"].id
    emp_id = UUID(employee["employee_id"])
    url = f"/api/v1/driver/organizations/{org_id}"
    assert client.put(url + "/activation", headers=admin).status_code == 200
    now = datetime.now(timezone.utc)
    today = now.astimezone(ZoneInfo(seed["org"].timezone)).date()

    async def prepare():
        async with AsyncSession(engine) as db:
            emp = await db.get(Employee, emp_id)
            emp.service_line = "manpower"
            record = AttendanceRecord(
                organization_id=org_id, employee_id=emp_id, office_id=UUID(employee["office_id"]),
                attendance_type="check_in", actual_check_in=now, occurred_at=now,
                attendance_date=today, status="active", idempotency_key="driver-test-open",
            )
            db.add(record)
            await db.flush()
            key = record.id
            await db.commit()
            return key

    record_id = asyncio.run(prepare())
    data = {"employee_ids": [str(emp_id)], "effective_date": today.isoformat()}
    for confirm in (False, True):
        resp = client.post(url + "/transfers", headers=admin, json={**data, "confirm": confirm})
        assert resp.status_code == 200, resp.text
        assert resp.json()["currently_busy"] == [str(emp_id)]
        assert resp.json()["confirmed"] == confirm

    async def finish():
        async with AsyncSession(engine) as db:
            emp = await db.get(Employee, emp_id)
            assert emp.service_line == "manpower"
            transfer = await db.get(DriverTransfer, emp_id)
            assert transfer.applied_at is None
            record = await db.get(AttendanceRecord, record_id)
            record.actual_check_out = now
            await db.flush()
            await apply_due(db, await db.get(Organization, org_id), now + timedelta(seconds=1))
            assert emp.service_line == "driver"
            assert transfer.applied_at == now + timedelta(seconds=1)
            await db.commit()

    asyncio.run(finish())
    permissions = client.get("/api/v1/auth/permissions", headers=employee["headers"])
    assert permissions.status_code == 200, permissions.text
    assert permissions.json()["service_type"] == "driver"
    for line, total in (("manpower", 1), ("driver", 0)):
        resp = client.get(f"/api/v1/attendance/records?service_line={line}", headers=admin)
        assert resp.status_code == 200, resp.text
        assert resp.json()["total"] == total


def test_custom_point_is_used_by_postgis(client, seed, employee):
    import asyncio
    from datetime import datetime, timezone
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.attendance.services.geofence import validate_geofence
    from tests.conftest import engine

    async def check():
        async with AsyncSession(engine) as db:
            now = datetime.now(timezone.utc)
            for mode, expected in (("custom", "inside"), ("pool", "outside")):
                geo = await validate_geofence(
                    db, organization_id=seed["org"].id, office_id=UUID(employee["office_id"]),
                    latitude=-6.3, longitude=106.7, gps_accuracy_meters=5,
                    policy={"driver_location": {"mode": mode, "longitude": 106.7, "latitude": -6.3},
                            "geofence_radius_meters": 50},
                    device_timestamp=now, server_timestamp=now,
                )
                assert geo.status == expected

    asyncio.run(check())


def test_free_driver_requires_face_and_gps(client, seed, enrolled_employee, monkeypatch):
    import asyncio
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.core.config import get_settings
    from app.models.entities import Employee, Organization
    from tests.conftest import engine

    async def prepare():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            org.driver_enabled = True
            org.driver_settings = {"unscheduled": True, "work_mode": "flexible", "version": 1, "overtime_minutes": 30}
            emp = await db.get(Employee, UUID(enrolled_employee["employee_id"]))
            emp.service_line = "driver"
            await db.commit()

    asyncio.run(prepare())
    settings = get_settings()
    url = "/api/v1/attendance/sessions"
    headers = enrolled_employee["headers"]
    monkeypatch.setattr(settings, "biometric_enabled", False)
    blocked = client.post(url, headers=headers, json={"event_type": "check_in"})
    assert blocked.status_code == 422 and blocked.json()["code"] == "biometric_unavailable"
    monkeypatch.setattr(settings, "biometric_enabled", True)
    session = client.post(url, headers=headers, json={"event_type": "check_in"})
    assert session.status_code in (200, 201), session.text
    assert session.json()["requires_gps_capture"]
    assert session.json()["verification_session_id"]
