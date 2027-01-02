import asyncio
import base64
import os
from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.driver.placements import apply_placements
from app.driver.portal import remind
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientServiceContract,
    DriverLicense,
    DriverOrder,
    Employee,
    EmployeeOffice,
    Organization,
    PolicyNotice,
    User,
)
from tests.conftest import engine, secondary_headers
from tests.test_driver_mobile import BASE, DASH, configure, submit
from tests.test_driver_trips import ORDERS, ROUTE

ROOT = "/api/v1/driver"


def test_client_driver_lifecycle(client, seed, enrolled_employee, monkeypatch):
    worker = enrolled_employee
    headers = worker["headers"]
    org = seed["org"].id
    person, office = UUID(worker["employee_id"]), UUID(worker["office_id"])
    root = f"{ROOT}/organizations/{org}"
    today = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    monkeypatch.setattr(get_settings(), "biometric_enabled", True)
    monkeypatch.setattr(
        get_settings(), "driver_document_key", base64.b64encode(os.urandom(32)).decode()
    )
    asyncio.run(
        configure(seed, worker, unscheduled=True, temporary=True, accepted_classes={"Mobil": ["A"]})
    )
    hr, pic, boss = [
        secondary_headers(client, seed, email=role + "81@example.com", roles=[role])
        for role in ("hr_admin", "client_viewer", "supervisor")
    ]
    a, b, c, d = [uuid4() for _ in range(4)]

    async def setup():
        async with AsyncSession(engine) as db:
            user = await db.scalar(
                select(User.id).where(User.email == "client_viewer81@example.com")
            )
            employee = await db.get(Employee, person)
            employee.manager_id = await db.scalar(
                select(Employee.id).where(Employee.email == "supervisor81@example.com")
            )
            db.add(
                DriverLicense(
                    employee_id=person,
                    organization_id=org,
                    category="Penempatan klien",
                    license_class="A",
                    expires_on=date(2099, 1, 1),
                    document=b"fixture",
                )
            )
            for company, contract, name in [(a, c, "A"), (b, d, "B")]:
                db.add(ClientCompany(id=company, organization_id=org, name=name, code=name))
                await db.flush()
                db.add(
                    ClientServiceContract(
                        id=contract,
                        organization_id=org,
                        client_company_id=company,
                        office_id=office,
                        service_line="driver",
                        start_date=today,
                    )
                )

            await db.commit()
            return user

    user = asyncio.run(setup())
    assert client.get(DASH, headers=headers).json()["status"] == "blocked"
    assert (
        client.post(
            BASE + "/sessions", headers=headers, json={"event_type": "check_in"}
        ).status_code
        == 409
    )
    plan = dict(
        employee_id=str(person),
        start_date=str(today),
        end_date=str(today),
        work_mode="flexible",
        contract_ids=[str(c)],
    )
    url = root + "/placements"
    assert client.post(url, headers=pic, json=plan).status_code == 403
    assert (
        client.post(url, headers=hr, json=plan | {"contract_ids": [str(c), str(d)]}).status_code
        == 422
    )
    result = client.post(url, headers=hr, json=plan)
    assert result.status_code == 201 and result.json()["applied"], result.text
    assert client.post(url, headers=hr, json=plan).status_code == 409
    listing = client.get(
        root + "/driver-roster", params={"office_id": office, "day": today}, headers=hr
    )
    assert listing.json()["team"][0]["contract"] == str(c)
    assert client.get(ROOT + "/monitor", headers=boss).json()["drivers"][0]["offices"][0][
        "contract"
    ] == str(c)
    for company, expected in [(a, [str(person)]), (b, []), (uuid4(), [])]:
        view = client.get(ROOT + "/monitor", headers=boss, params={"client_id": company}).json()
        assert {item["id"] for item in view["clients"]} == {str(a), str(b)}
        assert [driver["id"] for driver in view["drivers"]] == expected
        assert [item["id"] for item in view["contracts"]] == (
            [str(c)] if company == a else [str(d)] if company == b else []
        )
    assert client.get(url, headers=hr).json()["history"][0]["client_id"] == str(a)
    assert [item["id"] for item in client.get(DASH, headers=headers).json()["contracts"]] == [
        str(c)
    ]
    order = dict(employee_id=str(person), office_id=str(office), contract_id=str(c), route=ROUTE)
    assert client.get(root + "/placements", headers=hr).json()["unlinked"][0]["id"] == str(user)
    assert (
        client.put(f"{root}/clients/{a}/members/{user}?role=viewer", headers=hr).status_code == 200
    )
    assert client.put(f"{root}/clients/{b}/members/{user}?role=main", headers=hr).status_code == 409
    assert client.post(ORDERS, headers=pic, json=order).status_code == 403
    for bad in (None, str(d)):
        assert (
            client.post(ORDERS, headers=boss, json=order | {"contract_id": bad}).status_code == 403
        )
    role = f"{root}/clients/{a}/members/{user}?role="
    assert client.put(role + "operations", headers=hr).status_code == 200
    res = client.post(ORDERS, headers=pic, json=order)
    assert res.status_code == 201, res.text
    key = res.json()["id"]
    assert (
        client.post(
            f"{ORDERS}/{key}/decision", headers=headers, json={"choice": "accept"}
        ).status_code
        == 200
    )
    record = submit(client, headers, "check_in")["attendance_id"]
    portal = ROOT + "/portal"
    with monkeypatch.context() as rollout:
        rollout.setattr(get_settings(), "client_portal_pilot_ids", {b})
        assert client.get(portal, headers=pic).status_code == 403
        assert client.get(ROOT + "/reports/attendance", params={"start": today, "end": today}, headers=pic).status_code == 403
        assert not client.get("/api/v1/auth/permissions", headers=pic).json()["permissions"]["driver.reports"]
        rollout.setattr(get_settings(), "client_portal_pilot_ids", {a})
        assert client.get(portal, headers=pic).status_code == 200
        rollout.setattr(get_settings(), "client_portal_enabled", False)
        assert client.get(portal, headers=pic).status_code == 403
    assert client.get(portal, headers=pic).json()["drivers"][0]["status"] == "Standby"
    report = client.get(
        ROOT + "/reports/attendance", params={"start": today, "end": today}, headers=pic
    )
    assert report.json()["rows"][0][2:4] == [1, 1], report.text
    temp = client.post(
        root + "/temporary-vehicles", headers=headers, json={"plate": "QA81", "model": "Uji"}
    ).json()["id"]
    approve = f"{ROOT}/temporary/{temp}/approve?kind=Mobil"
    assert client.post(approve, headers=pic).status_code == 403
    assert client.post(approve, headers=boss).status_code == 200
    assert client.get(DASH, headers=headers).json()["vehicles"][0]["id"] == temp
    tomorrow = today + timedelta(days=1)
    move = plan | dict(start_date=str(tomorrow), end_date=None, contract_ids=[str(d)])
    assert client.post(url, headers=hr, json=move).status_code == 201

    async def advance():
        async with AsyncSession(engine) as db:
            organization = await db.get(Organization, org)
            now = datetime.now(UTC)
            await apply_placements(db, organization, now + timedelta(days=1))
            assert (await db.get(DriverOrder, UUID(key))).status == "accepted"
            row = await db.get(AttendanceRecord, UUID(record))
            row.actual_check_out = row.actual_check_in + timedelta(hours=9)
            row.actual_work_minutes, row.overtime_minutes = 540, 60
            row.attendance_status, row.assignment_review_required = "present", False
            await db.flush()
            await apply_placements(db, organization, now + timedelta(days=1))
            assert (await db.get(DriverOrder, UUID(key))).status == "reassign"
            await db.commit()

    asyncio.run(advance())
    assert not client.get(DASH, headers=headers).json()["vehicles"]
    path = "/api/v1/reports/overtime/" + record

    def send(who, action):
        return client.post(path, headers=who, json={"action": action, "minutes": 45})

    assert send(headers, "request").status_code == 200
    assert send(boss, "verify").status_code == 409
    decision = portal + "/overtime/" + record
    body = {"action": "reject", "version": 1}
    assert client.post(decision, headers=pic, json=body).status_code == 403
    assert client.put(role + "main", headers=hr).status_code == 200
    assert client.get(portal, headers=pic).json()["overtime"][0]["version"] == 1
    assert client.post(decision, headers=pic, json=body).status_code == 422
    assert client.post(decision, headers=pic, json=body | {"reason": "Koreksi"}).status_code == 200
    assert send(headers, "request").status_code == 200

    async def reminders():
        async with AsyncSession(engine) as db:
            organization = await db.get(Organization, org)
            for hours in (25, 25, 49, 49):
                await remind(db, organization, datetime.now(UTC) + timedelta(hours=hours))
            events = list(
                await db.scalars(
                    select(PolicyNotice.event).where(PolicyNotice.event.like("driver-pic:%h"))
                )
            )
            assert sum(e.endswith("24h") for e in events) == 1
            assert sum(e.endswith("48h") for e in events) == 2

    asyncio.run(reminders())
    assert (
        client.post(decision, headers=pic, json={"action": "confirm", "version": 1}).status_code
        == 409
    )
    assert (
        client.post(decision, headers=pic, json={"action": "confirm", "version": 3}).status_code
        == 200
    )
    assert send(boss, "verify").status_code == 200
    assert send(hr, "approve").status_code == 200


def test_backup_requires_same_client_even_at_shared_office(client, seed, employee):
    org = seed["org"].id
    hr = secondary_headers(client, seed, email="hrbackup@example.com", roles=["hr_admin"])
    office = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])
    today = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    contracts = [uuid4(), uuid4()]
    asyncio.run(configure(seed, employee))

    async def setup():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            backups = []
            for i in range(2):
                company = ClientCompany(organization_id=org, name=f"Site {i}", code=f"C{i}")
                driver = Employee(
                    organization_id=org,
                    full_name=f"Cadangan {i}",
                    employee_number=f"BK{i}",
                    service_line="driver",
                )
                db.add_all([company, driver])
                await db.flush()
                db.add(
                    ClientServiceContract(
                        id=contracts[i],
                        organization_id=org,
                        client_company_id=company.id,
                        office_id=office,
                        service_line="driver",
                        start_date=today,
                    )
                )
                db.add(
                    EmployeeOffice(
                        employee_id=driver.id,
                        office_id=office,
                        organization_id=org,
                        is_primary=True,
                    )
                )
                backups.append(driver.id)
            await db.commit()
            return backups

    same, other = asyncio.run(setup())
    for driver, key in [(person, contracts[0]), (same, contracts[0]), (other, contracts[1])]:
        result = client.post(
            f"{ROOT}/organizations/{org}/placements",
            headers=hr,
            json=dict(
                employee_id=str(driver),
                start_date=str(today),
                contract_ids=[str(key)],
                reserve=driver != person,
            ),
        )
        assert result.status_code == 201, result.text
    base = "/api/v1/roster"
    post = client.post(
        base + "/posts",
        headers=hr,
        json=dict(office_id=str(office), name="Pool", code="POOL", service_line="driver"),
    )
    assert post.status_code == 201, post.text
    start = datetime.now(UTC) + timedelta(minutes=1)
    window = dict(
        post_id=post.json()["id"],
        office_id=str(office),
        duty_date=str(today),
        planned_start=start.isoformat(),
        planned_end=(start + timedelta(hours=2)).isoformat(),
    )
    assigned = client.post(
        base + "/assignments",
        headers=hr,
        json=dict(window, employee_id=str(person), service_line="driver"),
    )
    assert assigned.status_code == 201, assigned.text
    for backup, expected in [(other, 403), (same, 201)]:
        result = client.post(
            base + "/bko",
            headers=hr,
            json=dict(
                window,
                replacement_employee_id=str(backup),
                replaces_employee_id=str(person),
                reason="Sakit",
                idempotency_key=str(uuid4()),
            ),
        )
        assert result.status_code == expected, result.text


def test_monitor_client_before_first_driver(client, seed):
    from tests.conftest import auth_headers
    from tests.test_site_clients_api import URL, _payload

    async def enable():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            org.driver_enabled = True
            await db.commit()

    asyncio.run(enable())
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="monitor@example.com", roles=["hr_admin"])
    created = client.post(URL, headers=admin, json=_payload(service_lines=["security", "cleaning"]))
    assert created.status_code == 201
    site = created.json()
    path = f"{URL}/{site['id']}"
    assert client.get(ROOT + "/monitor", headers=hr).json()["clients"] == []
    updated = client.patch(
        path, headers=admin, json={"service_lines": ["security", "cleaning", "driver"]}
    )
    assert updated.status_code == 200
    assert "driver" in updated.json()["service_lines"]
    response = client.get(ROOT + "/monitor", headers=hr)
    assert response.status_code == 200
    assert response.json()["clients"] == [{"id": site["client_company_id"], "name": site["client_name"]}]
    assert response.json()["drivers"] == []
    assert response.json()["contracts"] == []
    supervisor = secondary_headers(client, seed, email="unassigned@example.com", roles=["supervisor"])
    async def assign_cleaning():
        async with AsyncSession(engine) as db:
            person = await db.scalar(select(Employee).where(Employee.email == "unassigned@example.com"))
            person.service_line = "cleaning"
            await db.commit()

    asyncio.run(assign_cleaning())
    assert not client.get("/api/v1/auth/permissions", headers=supervisor).json()["permissions"]["driver.monitor"]
    assert client.get(ROOT + "/monitor", headers=supervisor).json()["clients"] == []
    removed = client.patch(path, headers=admin, json={"service_lines": ["security", "cleaning"]})
    assert removed.status_code == 200
    assert client.get(ROOT + "/monitor", headers=hr).json()["clients"] == []
