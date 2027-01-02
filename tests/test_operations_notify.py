"""Only use scripts/test-isolated.sh. Providers are simulated."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.jobs.operations_delivery import process_one
from app.models.entities import OperationCase, UserRole
from app.models.operations_notify import OperationsDelivery as Delivery
from app.phase6.operations_notify import enqueue_operational_notice
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_phase6_api import _create_office

URL = "/api/v1/admin/dashboard/notifications"
factory = async_sessionmaker(engine, expire_on_commit=False)


def setup_site(client, seed):
    org = seed["org"].id
    office = UUID(_create_office(client, auth_headers(client), org)["id"])
    hr = secondary_headers(client, seed, email="hr@example.com", roles=["hr_admin"])
    admin = secondary_headers(
        client, seed, email="manager@example.com", roles=["office_admin"], office_id=office
    )
    people = client.get(f"{URL}/channels?office_id={office}", headers=hr)
    assert people.status_code == 200, people.text
    return org, office, hr, admin, {p["name"]: UUID(p["id"]) for p in people.json()["people"]}


def update(client, hr, office, channel, recipient, version=0):
    return client.put(
        f"{URL}/channels/{channel}?office_id={office}",
        headers=hr,
        json={
            "recipients": [str(recipient)] if recipient else [],
            "version": version,
            "enabled": bool(recipient),
        },
    )


async def emit(org, office, uid, key):
    async with factory.begin() as db:
        now = datetime.now(UTC)
        db.add(
            OperationCase(
                id=key,
                organization_id=org,
                office_id=office,
                service_line="security",
                duty_date=now.date(),
                shift_key=str(key),
                shortage=1,
                priority="high",
                status="new",
                opened_at=now,
                level=0,
                revision=1,
                history=[],
            )
        )
        for _ in range(2):
            await enqueue_operational_notice(db, org, office, "case", key, uid, urgent=True)


def test_push_retry_is_not_a_case_ack(client, seed):
    org, office, hr, admin, ids = setup_site(client, seed)
    key = uuid4()
    assert update(client, hr, office, "deputy", ids["hr"]).status_code == 200
    asyncio.run(emit(org, office, ids["manager"], key))
    deliveries = []

    async def fake(db, row):
        deliveries.append(row.id)
        return "retry" if len(deliveries) <= 3 else "sent"

    async def drain(n):
        for _ in range(n):
            async with factory.begin() as db:
                for row in await db.scalars(select(Delivery).where(Delivery.state == "queued")):
                    row.due = datetime.now(UTC) - timedelta(seconds=1)
                assert await process_one(db, push=fake)
                assert (await db.get(OperationCase, key)).status == "new"

    asyncio.run(drain(4))
    assert len(set(deliveries[:3])) == 1 and deliveries[3] != deliveries[0]
    mine = client.get(f"{URL}?office_id={office}", headers=admin).json()
    assert len(mine["items"]) == 2 and not mine["can_configure"]
    failed = client.get(f"{URL}?office_id={office}&failed=true", headers=hr).json()["items"]
    assert len(failed) == 1 and failed[0]["attempts"] == 3 and failed[0]["retry"]
    path = f"{URL}/{failed[0]['id']}/retry?office_id={office}"
    assert client.post(path, headers=admin).status_code == 403
    assert client.post(path, headers=hr).status_code == 200
    assert client.post(path, headers=hr).status_code == 409
    asyncio.run(drain(1))
    assert deliveries[-1] == deliveries[0]
    assert len(client.get(f"{URL}?office_id={office}", headers=hr).json()["items"]) == 4


def test_disabled_channels_and_revocation(client, seed):
    org, office, hr, admin, ids = setup_site(client, seed)
    other = _create_office(client, auth_headers(client), seed["other"].id)["id"]
    assert client.get(f"{URL}?office_id={other}", headers=hr).status_code == 403
    assert client.get(f"{URL}/channels?office_id={office}", headers=admin).status_code == 403
    assert update(client, admin, office, "email", ids["manager"]).status_code == 403
    assert update(client, hr, office, "email", uuid4()).status_code in (400, 422)
    key = uuid4()
    asyncio.run(emit(org, office, ids["manager"], key))
    assert {
        d["channel"] for d in client.get(f"{URL}?office_id={office}", headers=hr).json()["items"]
    } == {"dashboard", "push"}
    for channel in ("email", "whatsapp"):
        assert update(client, hr, office, channel, ids["manager"]).status_code == 200
        assert update(client, hr, office, channel, None).status_code == 409
    asyncio.run(emit(org, office, ids["manager"], uuid4()))

    async def digest():
        async with factory.begin() as db:
            await enqueue_operational_notice(db, org, office, "digest", uuid4(), None)

    asyncio.run(digest())
    assert update(client, hr, office, "whatsapp", None, 1).status_code == 200

    async def denied(db, row):
        raise AssertionError("revoked recipient reached a provider")

    async def drain():
        async with factory.begin() as db:
            role = await db.scalar(select(UserRole).where(UserRole.user_id == ids["manager"]))
            await db.delete(role)
        async with factory.begin() as db:
            while await process_one(db, push=denied, external=denied):
                pass
            records = (
                await db.scalars(select(Delivery).where(Delivery.channel != "dashboard"))
            ).all()
            assert len(records) == 4
            assert {r.state for r in records} == {"cancelled"}

    asyncio.run(drain())
    assert client.get(f"{URL}?office_id={office}", headers=admin).status_code == 403


def test_stale_allowlist_and_closed_case_cancel_before_transport(client, seed):
    org, office, hr, _, ids = setup_site(client, seed)
    assert update(client, hr, office, "email", ids["manager"]).status_code == 200

    async def digest():
        async with factory.begin() as db:
            await enqueue_operational_notice(db, org, office, "digest", uuid4(), None)

    asyncio.run(digest())
    assert update(client, hr, office, "email", None, 1).status_code == 200
    assert update(client, hr, office, "email", ids["manager"], 2).status_code == 200
    key = uuid4()
    asyncio.run(emit(org, office, ids["manager"], key))

    async def denied(db, row):
        raise AssertionError("re-enabled rule resurrected a stale notice")

    async def drain():
        async with factory.begin() as db:
            case = await db.get(OperationCase, key)
            case.status = "closed"
            while await process_one(db, push=denied, external=denied):
                pass
            assert list(
                await db.scalars(select(Delivery.state).where(Delivery.channel != "dashboard"))
            ) == ["cancelled", "cancelled"]

    asyncio.run(drain())


def test_worker_isolates_failed_producer(monkeypatch):
    from app.jobs import operations_delivery
    from app.phase6 import operations_cases, shift_digest

    calls = []

    async def failed(db):
        calls.append("case")
        raise RuntimeError("synthetic")

    async def digest(db):
        calls.append("digest")
        return 0

    async def dispatch(db):
        calls.append("queue")
        return False

    monkeypatch.setattr(operations_cases, "escalate_due", failed)
    monkeypatch.setattr(shift_digest, "generate_shift_digests", digest)
    monkeypatch.setattr(operations_delivery, "process_one", dispatch)
    monkeypatch.setattr(operations_delivery, "AsyncSessionLocal", factory)
    assert not asyncio.run(operations_delivery.run_operations())
    assert calls == ["case", "digest", "queue"]


def test_external_socket_is_opt_in_and_uses_stable_ids(monkeypatch):
    import json
    import tempfile
    from pathlib import Path

    from app.jobs import operations_delivery as worker

    async def exercise():
        requests = []

        async def accept(reader, writer):
            data = json.loads(await reader.readline())
            requests.append(data)
            key = data["delivery_id"] if len(requests) > 1 else "mismatched"
            writer.write(f"sent {key}\n".encode())
            await writer.drain()
            writer.close()

        with tempfile.TemporaryDirectory(dir="/tmp") as directory:
            socket = str(Path(directory) / "relay.sock")
            monkeypatch.setattr(worker, "SOCKET", socket)
            monkeypatch.delenv("OPERATIONS_EMAIL_ENABLED", raising=False)
            monkeypatch.delenv("OPERATIONS_WHATSAPP_ENABLED", raising=False)
            async with await asyncio.start_unix_server(accept, path=socket):
                for channel, kind in (("email", "digest"), ("whatsapp", "case")):
                    row = Delivery(
                        id=uuid4(),
                        organization_id=uuid4(),
                        office_id=uuid4(),
                        recipient=uuid4(),
                        channel=channel,
                        kind=kind,
                    )
                    assert await worker.forward_local(None, row) == "blocked"
                    assert not requests
                    monkeypatch.setenv(f"OPERATIONS_{channel.upper()}_ENABLED", "1")
                    assert await worker.forward_local(None, row) == "retry"
                    assert await worker.forward_local(None, row) == "sent"
                    assert requests[0] == requests[1]
                    assert set(requests[0]) == {
                        "delivery_id",
                        "organization_id",
                        "office_id",
                        "recipient_id",
                        "channel",
                        "template",
                    }
                    requests.clear()

    asyncio.run(exercise())


def test_migration_matches_outbox(seed):
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    from app.models.operations_notify import OperationsChannel

    migration = import_module("migrations.versions.0118_operations_notify")

    def drill(conn):
        conn.exec_driver_sql("CREATE SCHEMA notice_drill")
        conn.exec_driver_sql("SET LOCAL search_path TO notice_drill, public")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            for model in (OperationsChannel, Delivery):
                columns = inspect(conn).get_columns(model.__tablename__, schema="notice_drill")
                assert {c["name"]: c["nullable"] for c in columns} == {
                    c.name: c.nullable for c in model.__table__.columns
                }
            migration.downgrade()

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())


def test_push_disabled_by_default_and_no_sensitive_payload(monkeypatch):
    from httpx import Response

    from app.jobs import operations_delivery
    from app.services import mobile_push

    class Synthetic:
        async def post(self, url, **kwargs):
            msg = kwargs["json"]["message"]
            assert "dashboard" in msg["notification"]["body"]
            assert msg["data"] == {"event_id": str(key)}
            assert msg["android"]["notification"]["tag"] == str(key)
            return Response(200, json={"name": "synthetic"})

    key = uuid4()
    monkeypatch.delenv("OPERATIONS_PUSH_ENABLED", raising=False)
    assert asyncio.run(operations_delivery.send_push(None, None)) == "blocked"
    assert (
        asyncio.run(
            mobile_push.deliver(Synthetic(), "synthetic", "fake", "fake", key, operations=True)
        )
        == "sent"
    )
