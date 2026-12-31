import asyncio
import base64
import io
import os
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import DriverLicense
from tests.conftest import auth_headers, engine, secondary_headers


def test_registry_private_documents_and_versions(client, seed, monkeypatch):
    org = seed["org"].id
    other = seed["other"].id
    root = f"/api/v1/driver/organizations/{org}"
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="hrtest@example.com", roles=["hr_admin"])
    user = secondary_headers(client, seed, email="worker@example.com", roles=["employee"])
    assert client.get(root + "/registry", headers=hr).status_code == 403
    assert client.put(root + "/activation", headers=admin).status_code == 200
    assert client.get(root + "/registry", headers=user).status_code == 403
    assert client.get(f"/api/v1/driver/organizations/{other}/registry", headers=hr).status_code == 403
    initial = client.get(root + "/registry", headers=hr).json()
    settings = initial["settings"] | {"accepted_classes": {"Mobil": ["A", "B1"]}}
    assert client.put(root + "/settings", headers=hr, json=settings).status_code == 200
    assert client.put(root + "/settings", headers=hr, json=settings).status_code == 409
    vehicle = dict(brand="Example", model="X", kind="Mobil", plate=" b 1234 XX ", ownership="company", status="active")
    path = root + "/vehicles/" + str(uuid4())
    assert client.put(path, headers=hr, json=vehicle).status_code == 200
    assert client.put(path, headers=hr, json=vehicle).status_code == 409
    assert client.put(root + "/vehicles/" + str(uuid4()), headers=hr,
                      json=vehicle | {"plate": "B1234XX"}).status_code == 409
    assert client.put(path, headers=hr, json=vehicle | {"status": "maintenance", "version": 1}).status_code == 200
    employee = client.post(f"/api/v1/employees?organization_id={org}", headers=hr,
        json={"employee_number": "D02", "full_name": "Test Driver", "service_line": "driver"}).json()["id"]
    image = io.BytesIO()
    Image.new("RGB", (96, 96)).save(image, "PNG")
    data = dict(category="Direksi", number="SYNTHETIC-1234", license_class="A", expires_on="2032-01-01",
                photo=base64.b64encode(image.getvalue()).decode())
    monkeypatch.setattr(get_settings(), "driver_document_key", None)
    assert client.put(root + "/licenses/" + employee, headers=hr, json=data).status_code == 503
    monkeypatch.setattr(get_settings(), "driver_document_key", base64.b64encode(os.urandom(32)).decode())
    assert client.put(root + "/licenses/" + employee, headers=hr, json=data).status_code == 200
    registry = client.get(root + "/registry", headers=hr)
    assert registry.json()["drivers"][0]["license_class"] == "A"
    assert registry.json()["vehicles"][0]["status"] == "maintenance"
    assert data["number"] not in registry.text and data["photo"] not in registry.text
    doc = root + "/documents/license/" + employee
    assert client.get(doc, headers=user).status_code == 403
    result = client.get(doc, headers=hr)
    assert result.json()["number"] == data["number"]
    assert "no-store" in result.headers["cache-control"]

    async def verify():
        async with AsyncSession(engine) as db:
            row = await db.get(DriverLicense, UUID(employee))
            await db.refresh(row, ["document"])
            assert data["number"].encode() not in row.document
    asyncio.run(verify())


def test_transfer_worker_retries_open_attendance_and_only_applies_once(client, seed, employee):
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker

    from app.driver.transfers import run
    from app.models.entities import AttendanceRecord, AuditLog, DriverTransfer, Employee, Organization

    factory = async_sessionmaker(engine, expire_on_commit=False)
    now = datetime.now(timezone.utc)
    org = seed["org"]
    emp_id = UUID(employee["employee_id"])

    async def exercise():
        async with factory() as db:
            tenant = await db.get(Organization, org.id)
            tenant.driver_enabled = True
            emp = await db.get(Employee, emp_id)
            emp.service_line = "manpower"
            today = now.astimezone(ZoneInfo(org.timezone)).date()
            db.add(DriverTransfer(employee_id=emp_id, organization_id=org.id,
                                  requested_by=seed["admin"].id, effective_date=today))
            record = AttendanceRecord(employee_id=emp_id, organization_id=org.id,
                office_id=UUID(employee["office_id"]), occurred_at=now, actual_check_in=now,
                attendance_type="check_in", status="active", attendance_date=today,
                idempotency_key="driver-worker")
            db.add(record)
            await db.commit()
        await run(factory)
        async with factory() as db:
            assert (await db.get(Employee, emp_id)).service_line == "manpower"
            entry = await db.get(AttendanceRecord, record.id)
            entry.actual_check_out = now
            await db.commit()
        await asyncio.gather(run(factory), run(factory))
        await run(factory)
        async with factory() as db:
            assert (await db.get(Employee, emp_id)).service_line == "driver"
            assert await db.scalar(select(func.count()).select_from(AuditLog).where(
                AuditLog.action == "driver.transfer_applied", AuditLog.organization_id == org.id)) == 1

    asyncio.run(exercise())


def test_temporary_vehicle_review_and_private_expiry_reminder(client, seed, employee):
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo

    from sqlalchemy import select

    from app.driver.reminders import queue_expiry
    from app.models.entities import Employee, Organization, PolicyNotice

    org_id = seed["org"].id
    root = f"/api/v1/driver/organizations/{org_id}"
    hr = secondary_headers(client, seed, email="registryhr@example.com", roles=["hr_admin"])
    emp_id = UUID(employee["employee_id"])
    now = datetime.now(ZoneInfo(seed["org"].timezone))

    async def setup():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, org_id)
            org.driver_enabled = True
            person = await db.get(Employee, emp_id)
            person.service_line = "driver"
            db.add(DriverLicense(organization_id=org_id, employee_id=emp_id, category="Direksi",
                                 license_class="A", expires_on=now.date() + timedelta(days=14), document=b"fixture"))
            await db.commit()

    asyncio.run(setup())
    temp = root + "/temporary-vehicles"
    sample = {"plate":"AB 001 X", "model":"Test"}
    assert client.post(temp, headers=employee["headers"], json=sample).status_code == 403
    assert client.put(root+"/settings", json={"accepted_classes":{"Mobil":["A"]}, "temporary":True},
                      headers=hr).status_code == 200
    result = client.post(temp, headers=employee["headers"], json=sample)
    assert result.status_code == 201, result.text
    key = result.json()["id"]
    check = root + f"/eligibility/{emp_id}/{key}"
    assert not client.get(check, headers=hr).json()["eligible"]
    vehicle = sample | {"kind":"Mobil", "brand":"Contoh", "status":"active", "ownership":"rental", "version":1}
    assert client.put(root+"/vehicles/"+key, headers=hr, json=vehicle).status_code == 200
    assert client.get(check, headers=hr).json()["eligible"]
    assert client.get(check, headers=employee["headers"]).status_code == 403

    async def reminders():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, org_id)
            for _ in range(2):
                await queue_expiry(db, org, now)
            rows = list(await db.scalars(select(PolicyNotice).where(PolicyNotice.organization_id == org_id)))
            assert len(rows) == 2
            assert all("14 hari" in r.message and str(emp_id) not in r.message for r in rows)
    asyncio.run(reminders())


def test_expired_or_mismatching_license_blocked():
    from datetime import date
    from types import SimpleNamespace
    from app.driver.registry import eligibility, Rules

    today = date(2030, 1, 2)
    vehicle = SimpleNamespace(status="active", details={"kind":"Mobil"})
    rules = Rules(accepted_classes={"Mobil":["A"]})
    row = SimpleNamespace(license_class="B", expires_on=today)
    assert eligibility(row, vehicle, rules, today) == "Golongan SIM tidak sesuai"
    row.license_class = "A"
    assert eligibility(row, vehicle, rules, today) is None
    row.expires_on = date(2030, 1, 1)
    assert eligibility(row, vehicle, rules, today) == "SIM kedaluwarsa"
