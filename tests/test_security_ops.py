import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, RosterAssignment
from tests.conftest import auth_headers, engine


def setup_site(client, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    result = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=admin,
        json={
            "name": "Security test",
            "code": "TEST-SEC",
            "user_ids": [],
            "contracts": [
                {"office_id": site, "service_line": "security", "start_date": "2024-01-01"}
            ],
        },
    )
    assert result.status_code == 201, result.text
    post = client.post(
        "/api/v1/roster/posts",
        headers=admin,
        json={
            "name": "Gerbang",
            "code": "G1",
            "service_line": "security",
            "office_id": site,
            "require_handover_for_checkout": True,
        },
    )
    assert post.status_code == 201, post.text
    return admin, "/api/v1/guard/security/" + site, post.json()["id"]


def test_presence_requires_confirmation(client, seed, employee):
    admin, path, post = setup_site(client, employee)
    assert client.get(path + "/posts", headers=employee["headers"]).status_code == 403
    policy = {
        "version": 0,
        "minimum": 1,
        "method": "leader",
        "critical": True,
        "interval_minutes": 60,
    }
    r = client.put(f"{path}/posts/{post}", headers=admin, json=policy)
    assert r.status_code == 200, r.text
    assert client.put(f"{path}/posts/{post}", headers=admin, json=policy).status_code == 409
    now = datetime.now(UTC)

    async def prepare():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            scope = {
                "organization_id": seed["org"].id,
                "office_id": UUID(employee["office_id"]),
                "employee_id": UUID(employee["employee_id"]),
            }
            record = AttendanceRecord(
                **scope,
                attendance_type="check_in",
                status="active",
                occurred_at=now,
                idempotency_key=str(uuid4()),
                attendance_date=now.date(),
                actual_check_in=now,
                check_in_status="accepted",
                attendance_status="present",
            )
            db.add(record)
            await db.flush()
            assignment = RosterAssignment(
                **scope,
                post_id=UUID(post),
                service_line="security",
                duty_date=now.date(),
                planned_start=now - timedelta(minutes=30),
                planned_end=now + timedelta(hours=1),
                status="checked_in",
                attendance_record_id=record.id,
            )
            db.add(assignment)
            await db.commit()
            return assignment.id

    key = asyncio.run(prepare())
    row = client.get(path + "/posts", headers=admin).json()[0]
    assert len(row["people"]) == 1 and row["shortage"] == 1
    assert client.post(f"{path}/confirm/{key}", headers=admin).status_code == 200
    assert client.post(f"{path}/confirm/{key}", headers=admin).status_code == 409
    assert client.get(path + "/posts", headers=admin).json()[0]["shortage"] == 0

    async def late():
        from app.guard.security_worker import escalate

        async with AsyncSession(engine) as db:
            assert await escalate(db, now + timedelta(minutes=55)) == 0
            assert await escalate(db, now + timedelta(minutes=65)) == 1
            assert await escalate(db, now + timedelta(minutes=70)) == 0
            await db.commit()

    asyncio.run(late())
    assert client.get(path + "/history/gap", headers=admin).json()[0]["subject"] == str(key)


def test_book_incidents_and_visitors(client, seed, employee):
    from tests.conftest import secondary_headers

    admin, path, post = setup_site(client, employee)
    site = employee["office_id"]
    other = secondary_headers(
        client, seed, email="review@example.com", roles=["office_admin"], office_id=site
    )
    visitor = {
        "visitor_name": "Tamu sintetis",
        "purpose": "Rapat",
        "host_name": "Penerima",
        "badge": "K-1",
        "admission": "host",
        "vehicle": "V1",
        "request_id": str(uuid4()),
    }
    key = client.post(path + "/visitors", headers=admin, json=visitor).json()["id"]
    assert client.post(path + "/visitors", headers=admin, json=visitor).json()["id"] == key
    assert (
        client.post(
            path + "/visitors", headers=admin, json={**visitor, "request_id": str(uuid4())}
        ).status_code
        == 409
    )
    assert len(client.get(path + "/visitors", headers=admin).json()) == 1
    assert client.post(path + "/exit/" + key, headers=admin).status_code == 200
    assert client.get(path + "/visitors", headers=admin).json() == []

    async def expired():
        from app.models.entities import VisitorLog
        from app.models.security_journal import SecurityEntry

        async with AsyncSession(engine) as db:
            log = await db.get(VisitorLog, UUID(key))
            log.checked_out_at = datetime.now(UTC) - timedelta(days=2)
            log.checked_in_at = log.checked_out_at - timedelta(minutes=15)
            db.add(
                SecurityEntry(
                    organization_id=seed["org"].id,
                    office_id=UUID(site),
                    subject=UUID(site),
                    kind="visitor_retention",
                    version=1,
                    details={"retain_days": 1},
                )
            )
            await db.commit()

    asyncio.run(expired())
    old = "/api/v1/guard/visitors"
    assert client.get(old, headers=admin).json() == []
    assert (
        client.get(old + "/page?status=history&office_id=" + site, headers=admin).json()["items"]
        == []
    )
    assert client.post(old + "/" + key + "/checkout", headers=admin).status_code == 404
    assert client.post(path + "/visitors", headers=admin, json=visitor).status_code == 409
    note = {
        "post_id": post,
        "subject": str(uuid4()),
        "version": 0,
        "category": "handover",
        "detail": "Terima kunci",
        "inventory": "radio",
        "keys": "satu",
    }
    assert client.post(path + "/book", headers=admin, json=note).status_code == 200
    assert client.post(path + "/book", headers=admin, json=note).status_code == 409
    assert (
        client.post(
            path + "/book", headers=admin, json={**note, "version": 1, "keys": "dua"}
        ).status_code
        == 200
    )
    assert (
        len(client.get(path + "/history/book?subject=" + note["subject"], headers=admin).json())
        == 2
    )
    item = {
        "subject": str(uuid4()),
        "post_id": post,
        "version": 0,
        "category": "damage",
        "priority": "normal",
        "detail": "Kunci rusak",
        "evidence": "REF-1",
        "action": "Kunci diganti",
        "outcome": "Selesai",
        "investigation": "Catatan internal",
    }
    assert client.post(path + "/incident", headers=admin, json=item).status_code == 200
    url = path + "/approve/" + item["subject"] + "?version=1"
    assert client.post(url, headers=admin).status_code == 403
    review = client.post(url, headers=other)
    assert review.status_code == 200, review.text
    assert (
        client.post(
            path + "/incident",
            headers=admin,
            json={**item, "version": 2, "detail": "Perlu tindak lanjut"},
        ).status_code
        == 200
    )
    versions = client.get(
        path + "/history/incident?subject=" + item["subject"], headers=admin
    ).json()
    assert [v["details"]["approved"] for v in versions] == [False, True, False]
    assert client.get(path + "/history/incident", headers=employee["headers"]).status_code == 403


def test_emergency_delivery_and_escalation(client, seed, employee):
    from sqlalchemy import update

    from app.guard.security_worker import escalate
    from app.models.entities import Employee, PolicyNotice, User
    from tests.conftest import secondary_headers

    admin, path, _post = setup_site(client, employee)
    now = datetime.now(UTC)
    secondary_headers(
        client,
        seed,
        email="sos-watch@example.com",
        roles=["office_admin"],
        office_id=employee["office_id"],
    )

    async def setup():
        async with AsyncSession(engine) as db:
            await db.execute(
                update(Employee)
                .where(Employee.id == UUID(employee["employee_id"]))
                .values(service_line="security")
            )
            await db.commit()

    asyncio.run(setup())
    response = client.post(
        "/api/v1/guard/sos",
        headers=employee["headers"],
        json={
            "office_id": employee["office_id"],
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 12,
            "triggered_at": now.isoformat(),
            "idempotency_key": str(uuid4()),
        },
    )
    assert response.status_code == 201, response.text
    key = response.json()["id"]

    secondary_headers(
        client,
        seed,
        email="sos-next@example.com",
        roles=["office_admin"],
        office_id=employee["office_id"],
    )

    async def tick():
        from sqlalchemy import select

        async with AsyncSession(engine) as db:
            await db.execute(
                update(User).where(User.email == "sos-watch@example.com").values(is_active=False)
            )
            await db.execute(
                update(PolicyNotice)
                .where(PolicyNotice.event == "sos:" + key)
                .values(push_after=now + timedelta(minutes=1))
            )
            assert await escalate(db, now + timedelta(minutes=6)) == 1
            assert await escalate(db, now + timedelta(minutes=8)) == 0
            recipients = await db.scalars(
                select(User.email)
                .join(PolicyNotice, PolicyNotice.user_id == User.id)
                .where(PolicyNotice.event == f"sos:{key}:escalated")
            )
            addresses = list(recipients)
            assert addresses.count("sos-next@example.com") == 1
            assert "sos-watch@example.com" not in addresses
            await db.commit()

    asyncio.run(tick())
    sos = client.get(path + "/emergency", headers=admin).json()[0]
    assert sos["escalated"] and sos["push"] == "Terhambat"
    action = f"/api/v1/guard/sos/{key}/action"
    assert client.post(action, headers=admin, json={"action": "resolve"}).status_code == 422
    assert (
        client.post(
            action, headers=admin, json={"action": "resolve", "reason": "Simulasi selesai"}
        ).status_code
        == 200
    )
    assert client.get(path + "/emergency", headers=admin).json() == []
