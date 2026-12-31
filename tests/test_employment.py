import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, EmploymentExit, Organization, UserRole, utcnow
from app.services import employment_review as review
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_auth_placement import _office


def test_scheduled_exit_and_return(client, seed, employee):
    admin = secondary_headers(
        client, seed, email="staffreview@primary.example.com", roles=["hr_admin"]
    )
    base = "/api/v1/employees/" + employee["employee_id"]
    url = base + "/employment"
    foreign = secondary_headers(
        client,
        seed,
        email="foreign-exit@foreign.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    data = {"effective_on": "2032-04-01"}
    for headers in [foreign, employee["headers"], auth_headers(client)]:
        assert client.get(url, headers=headers).status_code == 403
        assert client.get(url + "/report", headers=headers).status_code == 403
        assert client.post(url + "/exit", headers=headers, json=data).status_code == 403

    def summary():
        res = client.get(url, headers=admin)
        assert res.status_code == 200
        return res.json()

    async def add_shifts():
        from datetime import date, time

        from app.models.entities import EmployeeDailyShift, Shift

        async with AsyncSession(engine) as db, db.begin():
            shift = Shift(
                organization_id=seed["org"].id,
                office_id=UUID(employee["office_id"]),
                code="MORNING",
                name="Pagi",
                start_time=time(8),
                end_time=time(16),
            )
            db.add(shift)
            await db.flush()
            for day in (date(2032, 3, 31), date(2032, 4, 1)):
                db.add(
                    EmployeeDailyShift(
                        employee_id=UUID(employee["employee_id"]),
                        organization_id=seed["org"].id,
                        work_date=day,
                        shift_id=shift.id,
                    )
                )

    asyncio.run(add_shifts())
    original = summary()
    assert len(original["work"]["jadwal"]) == 2
    proof = {"version": original["version"], "verified": True}
    assert client.post(url + "/verify", headers=admin, json=proof).status_code == 200
    assert summary()["checks"]["Kontrak"] is True
    assert original["checks"]["Akun"] and not original["checks"]["Perangkat"]
    assert original["period"] == 1 and original["roles"][0]["role"] == "employee"
    assert client.post(url + "/exit", headers=admin, json=data).status_code == 200
    assert client.post(url + "/exit", headers=admin, json=data).status_code == 409
    assert (
        client.delete(url + "/exit/" + summary()["exits"][0]["id"], headers=admin).status_code
        == 200
    )
    assert client.post(url + "/exit", headers=admin, json=data).status_code == 200
    assert summary()["work"]["jadwal"] == ["Shift harian · 2032-04-01"]
    key = next(i["id"] for i in summary()["exits"] if i["state"] == "scheduled")
    instant = datetime(2032, 3, 31, 17, tzinfo=UTC)

    async def apply(now):
        async with AsyncSession(engine) as db, db.begin():
            await review.execute(db, UUID(key), now)

    asyncio.run(apply(instant - timedelta(seconds=1)))
    me = "/api/v1/auth/me"
    assert client.get(me, headers=employee["headers"]).status_code == 200
    asyncio.run(apply(instant))
    asyncio.run(apply(instant))
    assert client.get(me, headers=employee["headers"]).status_code == 401
    assert not summary()["roles"]
    assert (
        client.post(
            url + "/handover/" + key, json={"replacement_id": str(uuid4())}, headers=admin
        ).status_code
        == 422
    )
    assert client.get(me, headers=employee["headers"]).status_code == 401
    assert (
        client.patch(
            base, headers=admin, json={"employment_status": "active", "hire_date": "2032-04-02"}
        ).status_code
        == 200
    )
    returned = summary()
    assert not returned["verified"]
    assert client.post(url + "/verify", headers=admin, json=proof).status_code == 409
    assert returned["period"] == 2 and not returned["roles"] and not returned["checks"]["Akun"]


def test_due_before_worker_and_daily_findings(client, seed, employee):
    admin = secondary_headers(
        client, seed, email="staffreview@primary.example.com", roles=["hr_admin"]
    )
    url = "/api/v1/employees/" + employee["employee_id"] + "/employment"

    async def simulate():
        async with AsyncSession(engine) as db, db.begin():
            org = await db.get(Organization, seed["org"].id)
            person = await db.get(Employee, UUID(employee["employee_id"]))
            for grant in await db.scalars(
                select(UserRole).where(UserRole.user_id == person.user_id)
            ):
                await db.delete(grant)
            db.add(
                EmploymentExit(
                    employee_id=person.id,
                    organization_id=org.id,
                    actor_id=seed["admin"].id,
                    state="scheduled",
                    effective_at=utcnow() - timedelta(seconds=1),
                )
            )
            await review.review(db, org, utcnow())
            await review.review(db, org, utcnow())

    asyncio.run(simulate())
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401
    assert "Tanpa peran" in client.get(url, headers=admin).json()["findings"]
    assert client.get(url + "/report", headers=admin).json()["findings"]


def test_transfer_removes_only_old_site(client, seed, employee):
    admin = secondary_headers(
        client, seed, email="staffreview@primary.example.com", roles=["hr_admin"]
    )
    path = "/api/v1/employees/" + employee["employee_id"]
    uid = client.get(path + "/account", headers=admin).json()["user_id"]
    new = _office(client, seed, "Pusat Baru", "PBR")

    async def grant():
        async with AsyncSession(engine) as db, db.begin():
            person = await db.get(Employee, UUID(employee["employee_id"]))
            db.add(
                UserRole(
                    user_id=person.user_id,
                    role_id=seed["roles"]["squad_leader"].id,
                    organization_id=person.organization_id,
                    office_id=UUID(employee["office_id"]),
                )
            )

    asyncio.run(grant())
    body = {"office_id": new, "effective_on": (utcnow() + timedelta(hours=7)).date().isoformat()}
    url = path + "/placements"
    before = client.post(url, headers=admin, json=body).json()
    assert len(before["access_before"]) == 2 and len(before["access_after"]) == 1
    assert client.post(url, headers=admin, json={**body, "preview": before}).status_code == 200
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401
    assert client.get(path + "/employment", headers=admin).json()["roles"] == before["access_after"]
    last = client.get(f"/api/v1/admin/users/{uid}/role-history", headers=admin).json()["items"][0]
    assert last["action"] == "employee.site_access_removed"
    assert len(last["before"]) == 2 and len(last["after"]) == 1


def test_immediate_exit_handover(client, seed, employee):
    from app.core.timezones import local_zone
    from app.models.entities import EmployeeOffice, Office, RosterAssignment

    headers = secondary_headers(
        client, seed, email="staffreview@primary.example.com", roles=["hr_admin"]
    )
    successor = secondary_headers(
        client, seed, email="successor@primary.example.com", roles=["supervisor"]
    )
    user_id = client.get("/api/v1/auth/me", headers=successor).json()["id"]
    base = "/api/v1/employees/" + employee["employee_id"]
    site = employee["office_id"]
    post = client.post(
        "/api/v1/roster/posts",
        headers=headers,
        json={"office_id": site, "name": "Pos Timur", "code": "POS-T", "service_line": "security"},
    ).json()

    async def setup():
        async with AsyncSession(engine, expire_on_commit=False) as db, db.begin():
            person = await db.get(Employee, UUID(employee["employee_id"]))
            replacement = await db.scalar(select(Employee).where(Employee.user_id == UUID(user_id)))
            replacement.service_line = "security"
            subordinate = Employee(
                organization_id=person.organization_id,
                employee_number="RPT-001",
                full_name="Tim Uji",
                manager_id=person.id,
            )
            db.add(subordinate)
            start = utcnow() + timedelta(days=4)
            office = await db.get(Office, UUID(site))
            task = RosterAssignment(
                organization_id=person.organization_id,
                employee_id=person.id,
                office_id=UUID(site),
                post_id=UUID(post["id"]),
                planned_start=start,
                planned_end=start + timedelta(hours=5),
                duty_date=start.astimezone(local_zone(office.timezone)).date(),
                service_line="security",
            )
            db.add(task)
            await db.flush()
            return str(task.id), str(subordinate.id), str(replacement.id)

    task, report, successor_id = asyncio.run(setup())
    assert (
        client.patch(base, headers=headers, json={"employment_status": "terminated"}).status_code
        == 200
    )
    summary = client.get(base + "/employment", headers=headers).json()
    assert summary["ended"] and task in summary["work"]["tugas"]
    route = base + "/employment/handover/" + summary["exits"][0]["id"]
    payload = {"replacement_id": successor_id}
    assert client.post(route, headers=headers, json=payload).status_code == 200
    assert (
        client.get("/api/v1/employees/" + report, headers=headers).json()["manager_id"]
        == successor_id
    )
    payload["assignment_id"] = task
    # A supervisor can take over reports without being placed at this post.
    # Transferring the roster duty itself requires a valid placement.
    unplaced = client.post(route, headers=headers, json=payload)
    assert unplaced.status_code == 422, unplaced.text
    assert "penempatan" in unplaced.json()["detail"]

    async def place_successor():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                EmployeeOffice(
                    organization_id=seed["org"].id,
                    employee_id=UUID(successor_id),
                    office_id=UUID(site),
                    is_primary=True,
                )
            )

    asyncio.run(place_successor())
    assigned = client.post(route, headers=headers, json=payload)
    assert assigned.status_code == 200, assigned.text
    assert client.post(route, headers=headers, json=payload).status_code == 409
    assert client.get("/api/v1/auth/me", headers=employee["headers"]).status_code == 401


def test_exit_revokes_device_bindings(client, employee, seed):
    from app.models.entities import InstallationKey, PersonalBinding, UserDevice

    async def prepare():
        async with AsyncSession(engine) as db, db.begin():
            person = await db.get(Employee, UUID(employee["employee_id"]))
            key = InstallationKey(
                organization_id=person.organization_id,
                installation_hash="local",
                fingerprint="synthetic",
                public_key=b"example",
                assurance="test",
                purpose="personal",
            )
            db.add(key)
            await db.flush()
            db.add(
                PersonalBinding(
                    organization_id=person.organization_id,
                    user_id=person.user_id,
                    employee_id=person.id,
                    key_id=key.id,
                    state="active",
                    actor_id=seed["admin"].id,
                    reason="synthetic",
                )
            )
            db.add(
                UserDevice(
                    organization_id=person.organization_id,
                    user_id=person.user_id,
                    device_id_hash="synthetic",
                )
            )
            return person.user_id

    uid = asyncio.run(prepare())
    path = "/api/v1/employees/" + employee["employee_id"]
    assert (
        client.patch(
            path, headers=auth_headers(client), json={"employment_status": "terminated"}
        ).status_code
        == 200
    )

    async def verify():
        async with AsyncSession(engine) as db:
            assert (
                await db.scalar(select(UserDevice.status).where(UserDevice.user_id == uid))
                == "revoked"
            )
            assert (
                await db.scalar(select(PersonalBinding.state).where(PersonalBinding.user_id == uid))
                == "revoked"
            )

    asyncio.run(verify())
