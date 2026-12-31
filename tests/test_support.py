import asyncio
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import AttendanceCorrectionRequest, Employee, SosEvent, User
from tests.conftest import engine, secondary_headers
from tests.test_device_replacements import Phone
from tests.test_web_security import account, web_account  # noqa: F401

URL = "/api/v1/support/tickets"


def report():
    return {
        "category": "sync",
        "message": "Sinkronisasi tertunda",
        "app_version": "1.0.0+4",
        "request_id": str(uuid4()),
    }


def test_cycle(client, enrolled_employee, account, monkeypatch):  # noqa: F811
    settings = get_settings()
    for flag in (
        "device_proofs_enabled",
        "device_registration_enabled",
        "device_replacement_enabled",
    ):
        monkeypatch.setattr(settings, flag, True)
    phone = Phone(client).headers()
    _, browser, issue = web_account(account)
    admin = {"Authorization": "Bearer " + issue(browser)["access_token"]}
    assert client.get(URL + "/access", headers=phone).json() == {"queue": False}
    assert client.get(URL + "/access", headers=admin).json() == {"queue": True}
    body = report()
    assert client.get(URL + "?queue=true", headers=phone).status_code == 403
    res = client.post(URL, headers=phone, json=body)
    assert res.status_code == 200, res.text
    item = res.json()
    path = URL + "/" + item["id"]
    assert client.post(URL, headers=phone, json=body).json()["number"] == item["number"]
    assert client.post(URL, headers=phone, json=dict(body, message="Berbeda")).status_code == 409
    for category in ("sos", "correction"):
        assert (
            client.post(URL, headers=phone, json=dict(body, category=category)).status_code == 422
        )
    assert client.get(path, headers=admin).status_code == 404
    assert client.get(URL + "?queue=true", headers=admin).json()[0]["status"] == "new"

    def change(status, handler=True):
        nonlocal item
        payload = {
            "request_id": str(uuid4()),
            "revision": item["revision"],
            "message": "Catatan uji",
            "status": status,
        }
        if handler:
            payload["priority"] = "high"
        result = client.post(
            path + "/status",
            headers=admin if handler else phone,
            json=payload,
            params={"queue": handler},
        )
        if result.status_code == 200:
            item = result.json()
        return result.status_code

    assert change("assigned", False) == 409
    assert change("resolved") == 409
    for state in ("assigned", "processing", "waiting"):
        assert change(state) == 200
    reply = {"request_id": str(uuid4()), "revision": 4, "message": "Sudah dicoba"}
    for _ in range(2):
        item = client.post(path + "/replies", headers=phone, json=reply).json()
        assert item["revision"] == 5
    assert (
        client.post(
            path + "/replies", headers=phone, json=dict(reply, request_id=str(uuid4()))
        ).status_code
        == 409
    )
    assert change("processing") == 200
    assert change("resolved") == 200
    assert item["resolved_at"]
    assert change("reopened", False) == 200
    detail = client.get(path, headers=phone).json()
    assert detail["owner"] and detail["priority"] == "high" and detail["resolved_at"] is None
    assert [e["status"] for e in detail["history"]] == [
        "new",
        "assigned",
        "processing",
        "waiting",
        "waiting",
        "processing",
        "resolved",
        "reopened",
    ]
    monkeypatch.setattr(settings, "support_writes_enabled", False)
    assert client.post(URL, headers=phone, json=report()).status_code == 503
    assert client.get(path, headers=phone).status_code == 200

    async def verify():
        async with AsyncSession(engine) as db:
            for model in (SosEvent, AttendanceCorrectionRequest):
                assert await db.scalar(select(func.count()).select_from(model)) == 0

    asyncio.run(verify())


def test_scope(client, seed, employee, monkeypatch):
    response = client.post(URL, headers=employee["headers"], json=report())
    path = URL + "/" + response.json()["id"]
    hr = secondary_headers(client, seed, email="handler@example.com", roles=["hr_admin"])
    outside = secondary_headers(
        client,
        seed,
        email="foreign@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    supervisor = secondary_headers(client, seed, email="manager@example.com", roles=["supervisor"])
    queue = path + "?queue=true"
    assert client.get(queue, headers=hr).status_code == 403
    assert client.get(path, headers=hr).status_code == 404

    async def grant():
        async with AsyncSession(engine) as db:
            users = dict((await db.execute(select(User.email, User.id))).all())
            return {
                seed["org"].id: {users["handler@example.com"], users["manager@example.com"]},
                seed["other"].id: {users["foreign@example.com"]},
            }

    monkeypatch.setattr(get_settings(), "support_handlers", asyncio.run(grant()))
    assert client.get(queue, headers=outside).status_code == 404
    assert client.get(queue, headers=supervisor).status_code == 404
    assert client.get(queue, headers=hr).status_code == 200
    assert (
        client.post(
            path + "/status?queue=true",
            headers=hr,
            json={
                "request_id": str(uuid4()),
                "revision": 1,
                "message": "Ambil",
                "status": "assigned",
            },
        ).status_code
        == 403
    )

    async def assign():
        async with AsyncSession(engine) as db:
            worker = await db.get(Employee, UUID(str(employee["employee_id"])))
            worker.permanent_manager_id = await db.scalar(
                select(Employee.id).where(Employee.email == "manager@example.com")
            )
            await db.commit()

    asyncio.run(assign())
    assert client.get(queue, headers=supervisor).status_code == 200

    monkeypatch.setattr(get_settings(), "support_handlers", {})
    assert client.get(queue, headers=supervisor).status_code == 403
    assert client.get(queue, headers=hr).status_code == 403
    assert client.get(URL + "/access", headers=hr).json() == {"queue": False}


def test_migration_in_disposable_schema():
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    migration = import_module("migrations.versions.0105_support")

    def check(conn):
        conn.exec_driver_sql("CREATE SCHEMA test_support_schema")
        conn.exec_driver_sql("SET LOCAL search_path TO test_support_schema")
        conn.exec_driver_sql("CREATE TABLE organizations (id uuid PRIMARY KEY)")
        conn.exec_driver_sql("CREATE TABLE users (id uuid PRIMARY KEY)")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT count(*) FROM support_events").scalar() == 0
            migration.downgrade()
            assert conn.exec_driver_sql("SELECT to_regclass('support_events')").scalar() is None

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(check)
            await conn.rollback()

    asyncio.run(run())
