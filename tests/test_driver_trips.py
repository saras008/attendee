import asyncio
import base64
import io
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import DriverVehicle, DriverLicense, Employee
from tests.conftest import engine, secondary_headers
from tests.test_driver_mobile import configure, submit, DASH, BASE

TRIPS = "/api/v1/driver/trips"
ORDERS = "/api/v1/driver/orders"
ROUTE = dict(destination="Pool", purpose="Antar jemput", instructed_by="PIC uji")


@pytest.fixture
def fleet(client, seed, enrolled_employee, monkeypatch):
    worker = enrolled_employee
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    monkeypatch.setattr(get_settings(), "driver_document_key", base64.b64encode(os.urandom(32)).decode())
    asyncio.run(configure(seed, worker, unscheduled=True, accepted_classes={"Mobil": ["A"]}, max_distance_km=50))
    ids = [uuid4(), uuid4()]
    boss = secondary_headers(client, seed, email="bosstrip@example.com", roles=["supervisor"])

    async def setup():
        async with AsyncSession(engine) as db:
            org_id = seed["org"].id
            person = await db.get(Employee, UUID(worker["employee_id"]))
            person.manager_id = await db.scalar(select(Employee.id).where(Employee.email == "bosstrip@example.com"))
            db.add(DriverLicense(employee_id=person.id, organization_id=org_id, category="Operasional",
                                 license_class="A", expires_on=date(2099, 1, 1), document=b"test"))
            for i, key in enumerate(ids):
                db.add(DriverVehicle(id=key, organization_id=org_id, plate=f"B123{i}", status="active",
                                     details={"kind": "Mobil"}, odometer=100))
            await db.commit()
    asyncio.run(setup())
    attendance = submit(client, worker["headers"], "check_in")
    image = io.BytesIO()
    Image.new("RGB", (96, 96)).save(image, "PNG")
    point = dict(latitude=-6.2, longitude=106.7, accuracy=5, mocked=False,
                 captured_at=datetime.now(timezone.utc).isoformat())
    evidence = dict(point=point, source="camera", photo=base64.b64encode(image.getvalue()).decode())
    return worker, boss, [str(i) for i in ids], evidence, attendance["attendance_id"]


def test_round_trip(client, fleet):
    worker, boss, ids, proof, attendance = fleet
    h = worker["headers"]
    post = lambda path, body: client.post(path, headers=h, json=body)
    data = dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)
    assert post(TRIPS, data | {"route": dict(ROUTE, instructed_by=" ")}).status_code == 422
    assert post(TRIPS, data | {"source": "gallery"}).status_code == 422
    assert post(TRIPS, data | {"contract_id": str(uuid4())}).status_code == 403
    assert post(TRIPS, data | {"km": 99}).status_code == 422
    response = post(TRIPS, data)
    assert response.status_code == 201, response.text
    url = TRIPS + "/" + response.json()["id"]
    assert post(TRIPS, data | {"vehicle_id": ids[1]}).status_code == 409
    point = dict(point=proof["point"])
    assert post(url+"/events", dict(point, action="stop", label="Bandara")).status_code == 200
    assert post(url+"/events", dict(point, action="wait")).status_code == 200
    assert post(BASE+"/sessions", {"event_type":"check_out"}).status_code == 409
    assert post(BASE+"/breaks/start", dict(attendance_id=attendance, idempotency_key=str(uuid4()))).status_code == 409
    day = client.get(DASH, headers=h).json()
    assert day["status"] == "waiting" and not day["action"] and not day["break_action"]
    assert day["active_trip"]["stops"] == ["Bandara"]
    assert post(url+"/events", dict(point, action="resume")).status_code == 200
    assert post(url+"/finish", dict(proof, action="complete", km=99)).status_code == 422
    assert post(url+"/finish", dict(proof, action="complete", km=170)).json()["flags"] == ["distance"]
    assert client.get(DASH, headers=h).json()["distance_km"] == 70
    submit(client, h, "check_out")


def test_orders_and_replacement(client, fleet):
    worker, boss, ids, proof, _ = fleet
    h = worker["headers"]
    order = dict(employee_id=worker["employee_id"], office_id=worker["office_id"], route=ROUTE)
    assert client.post(ORDERS, headers=h, json=order).status_code == 403
    res = client.post(ORDERS, headers=boss, json=order)
    assert res.status_code == 201, res.text
    key = res.json()["id"]
    url = ORDERS+"/"+key
    params = {"office_id": worker["office_id"]}
    assert client.get(ORDERS, headers=boss, params=params).json()[0]["id"] == key
    assert client.get(ORDERS, headers=h, params=params).status_code == 403
    assert client.post(url+"/decision", headers=h, json=dict(choice="reject")).status_code == 422
    assert client.post(url+"/decision", headers=h, json=dict(choice="reject", reason="Jadwal bentrok")).status_code == 200
    assert client.get(ORDERS, headers=boss, params=params).json()[0]["reason"] == "Jadwal bentrok"
    assert client.post(url+"/assign", headers=boss, json=dict(employee_id=worker["employee_id"])).status_code == 200
    assert client.post(url+"/decision", headers=h, json=dict(choice="accept")).status_code == 200
    res = client.post(TRIPS, headers=h, json=dict(proof, order_id=key, vehicle_id=ids[0], km=100))
    assert res.status_code == 201, res.text
    assert client.post(url+"/assign", headers=boss, json=dict(employee_id=worker["employee_id"])).status_code == 409
    first = res.json()["id"]
    assert client.post(TRIPS+"/"+first+"/finish", headers=h,
                       json=dict(proof, action="interrupt", reason="Ban bocor")).status_code == 200
    res = client.post(TRIPS, headers=h, json=dict(proof, previous_id=first, vehicle_id=ids[1], km=100))
    assert res.status_code == 201, res.text


def test_two_legs_and_parallel_start(client, fleet):
    worker, _, ids, proof, _ = fleet
    h = worker["headers"]
    data = dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: client.post(TRIPS, headers=h, json=data), range(2)))
    assert sorted(r.status_code for r in results) == [201, 409]
    first = next(r.json()["id"] for r in results if r.status_code == 201)
    assert client.post(TRIPS+"/"+first+"/finish", headers=h, json=dict(proof, action="complete", km=110)).status_code == 200
    second = client.post(TRIPS, headers=h, json=dict(data, km=110)).json()["id"]
    assert client.post(TRIPS+"/"+second+"/finish", headers=h, json=dict(proof, action="complete", km=120)).status_code == 200
    day = client.get(DASH, headers=h).json()
    assert day["distance_km"] == 20 and day["trip_count"] == 2


def test_two_drivers_race_for_same_vehicle(client, seed, fleet):
    from app.models.entities import AttendanceRecord, EmployeeOffice
    worker, _, ids, proof, _ = fleet
    second = secondary_headers(client, seed, email="otherdriver@example.com", roles=["employee"])

    async def setup():
        async with AsyncSession(engine) as db:
            org = seed["org"].id
            office = UUID(worker["office_id"])
            person = await db.scalar(select(Employee).where(Employee.email == "otherdriver@example.com"))
            person.service_line = "driver"
            now = datetime.now(timezone.utc)
            db.add(EmployeeOffice(employee_id=person.id, organization_id=org, office_id=office, is_primary=True))
            db.add(DriverLicense(employee_id=person.id, organization_id=org, category="Operasional",
                                 license_class="A", expires_on=date(2099, 1, 1), document=b"test"))
            db.add(AttendanceRecord(employee_id=person.id, organization_id=org, office_id=office,
                attendance_type="check_in", occurred_at=now, attendance_date=now.date(), actual_check_in=now,
                check_in_status="accepted", attendance_status="present", idempotency_key=str(uuid4()),
                service_line_at_entry="driver", policy_snapshot={"driver_location":{"mode":"free"}}))
            await db.commit()
    asyncio.run(setup())
    data = dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda h: client.post(TRIPS, headers=h, json=data), [worker["headers"], second]))
    assert sorted(r.status_code for r in results) == [201, 409], [r.text for r in results]
    loser = second if results[0].status_code == 201 else worker["headers"]
    winner = next(r.json()["id"] for r in results if r.status_code == 201)
    assert client.post(TRIPS+"/"+winner+"/finish", headers=loser, json=dict(proof, action="complete", km=120)).status_code == 409


def test_contract_signature_alerts_and_evidence(client, seed, fleet):
    from datetime import timedelta
    from app.driver.reminders import queue_trip_alerts
    from app.models.entities import ClientCompany, ClientServiceContract, DriverTrip, Organization, PolicyNotice
    worker, boss, ids, proof, _ = fleet
    h = worker["headers"]
    contract, company = uuid4(), uuid4()

    async def placement():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            from app.models.entities import DriverPlacement, AttendanceRecord
            person = await db.get(Employee, UUID(worker["employee_id"]))
            record = await db.scalar(select(AttendanceRecord).where(AttendanceRecord.employee_id == person.id))
            record.policy_snapshot = dict(record.policy_snapshot, driver_client=str(company), driver_contract=str(contract))
            (await db.get(DriverVehicle, UUID(ids[0]))).client_id = company
            org.driver_settings = dict(org.driver_settings, signature_clients=[str(company)])
            db.add(ClientCompany(id=company, organization_id=org.id, name="Uji", code="UJI"))
            await db.flush()
            db.add(ClientServiceContract(id=contract, client_company_id=company, organization_id=org.id,
                office_id=UUID(worker["office_id"]), service_line="driver", start_date=date(2020, 1, 1)))
            db.add(DriverPlacement(organization_id=org.id, employee_id=person.id, client_id=company,
                contract_ids=[str(contract)], start_date=date(2020,1,1), approved_by=person.user_id,
                applied_at=datetime.now(timezone.utc)))
            await db.commit()
    asyncio.run(placement())
    data = dict(proof, route=dict(ROUTE, estimate_minutes=10), vehicle_id=ids[0], km=100, contract_id=str(contract))
    assert client.post(TRIPS, headers=h, json=data | {"contract_id": None}).status_code == 403
    assert client.post(TRIPS, headers=h, json=data | {"vehicle_id": ids[1]}).status_code == 403
    response = client.post(TRIPS, headers=h, json=data)
    assert response.status_code == 201, response.text
    key = response.json()["id"]
    url = TRIPS+"/"+key
    assert client.get(url+"/evidence/start", headers=boss).headers["cache-control"] == "private, no-store"
    assert client.get(url+"/evidence/start", headers=h).json()["photo"].endswith(proof["photo"])
    payload = dict(proof, action="complete", km=110)
    assert client.post(url+"/finish", headers=h, json=payload).status_code == 422

    async def alerts():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            trip = await db.get(DriverTrip, UUID(key))
            for _ in range(2):
                await queue_trip_alerts(db, org, trip.started_at + timedelta(hours=25))
            assert trip.ended_at is None and set(trip.flags) == {"duration", "overnight"}
            notices = list(await db.scalars(select(PolicyNotice).where(PolicyNotice.event.like(f"trip:{key}:%"))))
            assert len(notices) == 4
            await db.commit()
    asyncio.run(alerts())
    assert client.post(url+"/finish", headers=h, json=dict(payload, signature=proof["photo"])).status_code == 200
    assert client.get(url+"/evidence/signature", headers=h).status_code == 200


def test_wait_and_drive_are_not_counted_twice():
    from types import SimpleNamespace
    from datetime import timedelta
    from app.driver.trips import summarize
    now = datetime.now(timezone.utc)
    trip = SimpleNamespace(started_at=now-timedelta(hours=5), ended_at=now, previous_id=None,
        events=[dict(action="wait", at=(now-timedelta(hours=4)).isoformat()),
                dict(action="resume", at=(now-timedelta(hours=1)).isoformat())],
        route={}, review=None, flags=[], id=uuid4(), status="completed", start_km=100, end_km=190)
    result = summarize([trip], now, 540)
    assert [result[k+"_minutes"] for k in ("driving", "waiting", "standby")] == [120, 180, 240]


def test_license_expires_during_trip(client, seed, fleet):
    from datetime import timedelta
    from zoneinfo import ZoneInfo
    from app.driver.reminders import queue_trip_alerts
    from app.models.entities import Organization, PolicyNotice

    worker, _, ids, proof, _ = fleet
    h = worker["headers"]
    key = client.post(TRIPS, headers=h, json=dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)).json()["id"]

    async def check():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            now = datetime.now(timezone.utc)
            license_row = await db.get(DriverLicense, UUID(worker["employee_id"]))
            license_row.expires_on = now.astimezone(ZoneInfo(org.timezone)).date()
            await db.flush()
            for _ in range(2):
                await queue_trip_alerts(db, org, now + timedelta(days=1))
            recipients = list(await db.scalars(select(PolicyNotice.user_id).where(
                PolicyNotice.event == f"trip:{key}:license-expired")))
            assert len(recipients) == len(set(recipients)) == 2
            await db.commit()
    asyncio.run(check())
    assert client.post(TRIPS + "/" + key + "/finish", headers=h, json=dict(proof, action="complete", km=110)).status_code == 200
