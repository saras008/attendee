import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientServiceContract,
    DriverLicense,
    DriverPlacement,
    Employee,
    EmployeeOffice,
    LeaveAbsence,
    Office,
    Organization,
    User,
)
from tests.conftest import auth_headers, engine, secondary_headers


def test_capacity_and_rollout_with_control(client, seed, monkeypatch):
    org = seed["org"].id
    superuser = auth_headers(client)
    secondary_headers(client, seed, email="reviewer@example.com", roles=["supervisor"])
    url = f"/api/v1/driver/organizations/{org}/outsourcing"
    people = [uuid4() for _ in range(9)]
    office, company, contract = uuid4(), uuid4(), uuid4()
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo("Asia/Jakarta")).date()
    old = uuid4()

    def record(person, *, legacy=False, key=None):
        return AttendanceRecord(
            id=old if legacy else uuid4(),
            organization_id=org,
            office_id=office,
            employee_id=person,
            occurred_at=now,
            attendance_type="check_in",
            attendance_date=today,
            service_line_at_entry="driver",
            actual_check_in=now - timedelta(hours=1),
            actual_check_out=None if legacy else now,
            check_in_status="accepted",
            attendance_status="present",
            policy_snapshot={} if legacy else {"driver_contract": str(key or contract)},
            idempotency_key=uuid4().hex,
        )

    async def setup():
        async with AsyncSession(engine) as db:
            tenant = await db.get(Organization, org)
            tenant.driver_enabled = True
            boss = await db.scalar(select(User.id).where(User.email == "reviewer@example.com"))
            db.add(
                Office(
                    id=office,
                    organization_id=org,
                    name="Test",
                    code="POS",
                    latitude=0,
                    longitude=0,
                    geofence_radius=100,
                )
            )
            db.add(ClientCompany(id=company, organization_id=org, name="Test", code="T"))
            for i, person in enumerate(people):
                db.add(
                    Employee(
                        id=person,
                        organization_id=org,
                        full_name=f"Driver {i}",
                        employee_number=f"TEST-{i}",
                        service_line="driver",
                    )
                )
            await db.flush()
            db.add(
                ClientServiceContract(
                    id=contract,
                    organization_id=org,
                    client_company_id=company,
                    office_id=office,
                    service_line="driver",
                    start_date=today - timedelta(days=30),
                    driver_policies=[
                        {
                            "effective": str(today),
                            "version": 1,
                            "positions": 10,
                            "supervisor": str(boss),
                            "classes": ["A"],
                        }
                    ],
                )
            )
            await db.flush()
            for person in people:
                db.add(
                    EmployeeOffice(
                        employee_id=person, organization_id=org, office_id=office, is_primary=True
                    )
                )
                db.add(
                    DriverPlacement(
                        employee_id=person,
                        organization_id=org,
                        client_id=company,
                        contract_ids=[str(contract)],
                        start_date=today,
                        approved_by=seed["admin"].id,
                        applied_at=now,
                    )
                )
                db.add(
                    DriverLicense(
                        employee_id=person,
                        organization_id=org,
                        category="Direksi",
                        license_class="A",
                        expires_on=today,
                        document=b"synthetic",
                    )
                )
            db.add(record(people[0], legacy=True))
            await db.commit()

    asyncio.run(setup())
    denied = client.put(url, headers=superuser)
    assert denied.status_code == 409 and "absensi" in denied.text

    async def resolve():
        async with AsyncSession(engine) as db:
            row = await db.get(AttendanceRecord, old)
            row.actual_check_out = now
            row.attendance_date = today - timedelta(days=1)
            doc = await db.get(DriverLicense, people[-1])
            doc.expires_on = today - timedelta(days=1)
            await db.commit()

    asyncio.run(resolve())
    denied = client.put(url, headers=superuser)
    assert denied.status_code == 409 and "SIM" in denied.text

    async def renew():
        async with AsyncSession(engine) as db:
            doc = await db.get(DriverLicense, people[-1])
            doc.expires_on = today + timedelta(days=60)
            await db.commit()

    asyncio.run(renew())
    monkeypatch.setattr(get_settings(), "driver_outsourcing_pilot_ids", {seed["other"].id})
    assert not client.get(url, headers=superuser).json()["can_activate"]
    blocked = client.put(url, headers=superuser)
    assert blocked.status_code == 409 and "P0" in blocked.text
    monkeypatch.setattr(get_settings(), "driver_outsourcing_pilot_ids", {org})
    assert client.put(url, headers=superuser).status_code == 200

    async def attendance():
        async with AsyncSession(engine) as db:
            for person in people[:-1]:
                db.add(record(person))
            db.add(record(people[-1], key=uuid4()))
            db.add(
                LeaveAbsence(
                    employee_id=people[-1],
                    organization_id=org,
                    start_date=today,
                    end_date=today,
                    leave_type="sick",
                )
            )
            await db.commit()

    asyncio.run(attendance())
    result = client.get(url, headers=superuser).json()
    site = result["contracts"][0]
    assert result["unique_drivers"] == site["filled"] == 9
    assert site["metrics"]["vacant"] == 1
    assert site["metrics"]["present"] == 8
    assert site["metrics"]["replacement_needed"] == site["metrics"]["on_leave"] == 1
    assert not {"trips", "plate", "vehicle", "journeys"} & site["metrics"].keys()

    async def branch():
        async with AsyncSession(engine) as db:
            original = await db.get(ClientServiceContract, contract)
            second = Office(
                organization_id=org,
                name="Cabang",
                code="BR2",
                latitude=0,
                longitude=0,
                geofence_radius=100,
            )
            db.add(second)
            await db.flush()
            agreement = ClientServiceContract(
                organization_id=org,
                client_company_id=company,
                office_id=second.id,
                service_line="driver",
                start_date=today,
                driver_policies=[original.driver_policies[0] | {"positions": 1}],
            )
            db.add(agreement)
            await db.flush()
            for placement in await db.scalars(
                select(DriverPlacement).where(DriverPlacement.employee_id.in_(people[:2]))
            ):
                placement.contract_ids = [str(contract), str(agreement.id)]
            await db.commit()

    asyncio.run(branch())
    across = client.get(url, headers=superuser).json()
    assert across["unique_drivers"] == 9
    assert sum(item["filled"] for item in across["contracts"]) == 11
    assert any("kapasitas" in message for message in across["blockers"])

    async def expire():
        async with AsyncSession(engine) as db:
            agreement = await db.get(ClientServiceContract, contract)
            agreement.end_date = today - timedelta(days=1)
            for extra in await db.scalars(
                select(ClientServiceContract).where(
                    ClientServiceContract.organization_id == org,
                    ClientServiceContract.id != contract,
                )
            ):
                extra.status = "inactive"
            control = await db.get(Organization, seed["other"].id)
            assert not control.driver_outsourcing and not control.driver_enabled
            await db.commit()

    asyncio.run(expire())
    expired = client.get(url, headers=superuser).json()
    assert expired["contracts"] == [] and expired["unplaced"] == 9


def test_mass_transfer_identity(client, seed):
    org = seed["org"].id
    admin = auth_headers(client)
    root = f"/api/v1/driver/organizations/{org}"
    assert client.put(root + "/activation", headers=admin).status_code == 200
    people = {uuid4(): f"MP-{i}" for i in range(50)}
    outsider = uuid4()

    async def populate():
        async with AsyncSession(engine) as db:
            for key, code in {**people, outsider: "CONTROL"}.items():
                db.add(
                    Employee(
                        id=key,
                        organization_id=org if key in people else seed["other"].id,
                        full_name=code,
                        employee_number=code,
                        service_line="manpower",
                    )
                )
            await db.commit()

    async def check(line):
        async with AsyncSession(engine) as db:
            records = list(await db.scalars(select(Employee).where(Employee.id.in_(people.keys()))))
            assert {row.id: row.employee_number for row in records} == people
            assert all(row.service_line == line for row in records)
            assert (await db.get(Employee, outsider)).service_line == "manpower"

    asyncio.run(populate())
    day = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    body = {"employee_ids": list(map(str, people)), "effective_date": str(day)}
    url = root + "/transfers"
    bad = dict(body, employee_ids=[*body["employee_ids"], str(outsider)], confirm=True)
    assert client.post(url, headers=admin, json=bad).status_code == 422
    preview = client.post(url, headers=admin, json=body)
    assert preview.json()["count"] == 50 and not preview.json()["confirmed"]
    asyncio.run(check("manpower"))
    assert client.post(url, headers=admin, json=body | {"confirm": True}).json()["confirmed"]
    asyncio.run(check("driver"))


def test_rollout_denies_unlisted_production(monkeypatch):
    from app.driver.outsourcing import rollout_allowed

    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "driver_outsourcing_pilot_ids", set())
    assert not rollout_allowed(uuid4())


def test_midnight_duration_notice_once(seed, employee):
    from uuid import UUID

    from app.driver.reminders import queue_open_duties
    from app.models.entities import PolicyNotice

    async def run():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            org.driver_enabled = org.driver_outsourcing = True
            worker = await db.get(Employee, UUID(employee["employee_id"]))
            worker.service_line = "driver"
            start = datetime(2026, 12, 31, 19, tzinfo=ZoneInfo("Asia/Jakarta"))
            row = AttendanceRecord(
                organization_id=org.id,
                employee_id=worker.id,
                office_id=UUID(employee["office_id"]),
                occurred_at=start,
                actual_check_in=start,
                attendance_type="check_in",
                attendance_date=start.date(),
                service_line_at_entry="driver",
                check_in_status="accepted",
                attendance_status="present",
                policy_snapshot={
                    "driver_outsourcing": True,
                    "driver_max_minutes": 720,
                    "driver_consecutive_days": 3,
                },
                idempotency_key=uuid4().hex,
            )
            db.add(row)
            await db.flush()
            notices = select(PolicyNotice.id).where(
                PolicyNotice.user_id == worker.user_id,
                PolicyNotice.event == f"driver-duration:{row.id}",
            )
            streak = select(PolicyNotice.id).where(
                PolicyNotice.user_id == worker.user_id,
                PolicyNotice.event == f"driver-days:{worker.id}:{start.date()}",
            )
            for offset in (1, 2):
                previous = start - timedelta(days=offset)
                past = AttendanceRecord(
                    organization_id=org.id,
                    employee_id=worker.id,
                    office_id=row.office_id,
                    occurred_at=previous,
                    actual_check_in=previous,
                    actual_check_out=previous + timedelta(hours=9),
                    attendance_type="check_in",
                    attendance_date=previous.date(),
                    service_line_at_entry="driver",
                    check_in_status="accepted",
                    attendance_status="present" if offset == 1 else "rejected",
                    idempotency_key=uuid4().hex,
                )
                db.add(past)
            await db.flush()
            await queue_open_duties(db, org, start + timedelta(minutes=719))
            assert not await db.scalar(streak)
            past.attendance_status = "present"
            await db.flush()
            assert not await db.scalar(notices)
            for minute in (720, 721):
                await queue_open_duties(db, org, start + timedelta(minutes=minute))
            assert len(list(await db.scalars(notices))) == 1
            assert len(list(await db.scalars(streak))) == 1
            assert row.attendance_date == start.date() and not row.actual_check_out

    asyncio.run(run())
