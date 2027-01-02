import asyncio
from datetime import datetime, timedelta
from importlib import import_module
from uuid import UUID

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import OperationCase
from app.models.operations_notify import OperationsDelivery
from app.phase6.operations_cases import escalate_due
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_dashboard_summary_round1 import JAKARTA, _assignment, _place, _post
from tests.test_phase6_api import _create_employee, _create_office

URL = "/api/v1/admin/dashboard/cases"


def test_detect_once_escalate_claim_verify_reopen(client, seed):
    admin = auth_headers(client)
    org = seed["org"].id
    site = _create_office(client, admin, org)
    other = _create_office(client, admin, org)
    employee = _create_employee(client, admin, org)
    _place(client, admin, org, employee, site)
    now = datetime.now(JAKARTA)
    _assignment(
        client,
        admin,
        org,
        site,
        _post(client, admin, site),
        employee,
        now - timedelta(minutes=10),
        now + timedelta(hours=1),
        now.date(),
    )
    manager = secondary_headers(
        client, seed, email="onsite@example.com", roles=["office_admin"], office_id=site["id"]
    )
    outside = secondary_headers(
        client, seed, email="elsewhere@example.com", roles=["office_admin"], office_id=other["id"]
    )
    reader = secondary_headers(client, seed, email="ro@example.com", roles=["auditor"])
    payload = {"office_id": site["id"], "service_line": "security"}
    assert client.get(URL, headers=reader).status_code == 403
    assert client.post(URL, headers=outside, json=payload).status_code == 403
    assert client.post(URL, headers=manager, json={**payload, "shortage": 9}).status_code == 422
    for _ in range(2):
        response = client.post(URL, headers=manager, json=payload)
        assert response.json() == {"count": 1}, response.text
    assert client.get(URL, headers=outside).json()["items"] == []
    assert client.get(URL, headers=manager, params={"service_line": "driver"}).status_code == 403

    def case(closed=False):
        (item,) = client.get(URL, headers=manager, params={"closed": closed}).json()["items"]
        return item

    initial = case()
    assert initial["revision"] == 1 and initial["shortage"] == 1
    due = datetime.fromisoformat(initial["due_at"])

    assert due - datetime.fromisoformat(initial["history"][0]["at"]) == timedelta(minutes=15)
    policy_url = URL + "/policy/" + site["id"]
    params = {"office_id": site["id"]}
    assert client.get(URL, headers=manager, params=params).json()["policy"] is None
    policy = client.get(URL, headers=admin, params=params).json()["policy"]
    policy["settings"]["high"] = 10
    assert client.put(policy_url, headers=manager, json=policy).status_code == 403
    assert (
        client.put(
            policy_url, headers=admin, json={"revision": 0, "settings": {"route": ["hr_admin"] * 4}}
        ).status_code
        == 422
    )
    assert client.put(policy_url, headers=admin, json=policy).status_code == 200
    assert client.put(policy_url, headers=admin, json=policy).status_code == 409
    assert client.get(URL, headers=admin, params=params).json()["policy"]["settings"]["high"] == 10

    async def worker():
        async with AsyncSession(engine) as first, AsyncSession(engine) as second:
            assert await escalate_due(first, now=due - timedelta(seconds=1)) == 0
            assert await escalate_due(first, now=due) == 1
            assert await escalate_due(second, now=due) == 0
            await first.commit()
            assert await escalate_due(second, now=due) == 0
            deliveries = list(
                await second.scalars(
                    select(OperationsDelivery).where(
                        OperationsDelivery.resource_id == UUID(initial["id"]),
                        OperationsDelivery.occurrence == "2",
                        OperationsDelivery.channel == "dashboard",
                    )
                )
            )
            assert len(deliveries) == 1

    asyncio.run(worker())
    current = case()
    assert current["level"] == 1 and current["history"][-1]["action"] == "escalate"
    assert datetime.fromisoformat(current["due_at"]) == due + timedelta(minutes=15)
    revision = current["revision"]

    def change(action, actor=manager, expected=200, rev=None):
        nonlocal revision
        result = client.post(
            URL + "/" + initial["id"],
            headers=actor,
            json={
                "revision": rev or revision,
                "action": action,
                "note": "Relief requested",
                "evidence": "REF-1",
            },
        )
        assert result.status_code == expected, result.text
        revision += int(expected == 200)

    change("accept", outside, 404)
    change("accept", rev=1, expected=409)
    change("accept")
    assert case()["responded_at"] and case()["due_at"] is None
    change("start")
    change("submit")
    change("verify", expected=403)
    change("return", admin)
    change("submit")
    change("verify", admin)
    assert case(True)["status"] == "closed"
    change("reopen", admin)
    item = case()
    assert item["owner"] is None and item["level"] == 0 and len(item["history"]) == revision


def test_migration_matches_case_model(seed):
    migration = import_module("migrations.versions.0117_operations_cases")

    def drill(conn):
        from sqlalchemy import inspect

        sql = conn.exec_driver_sql
        sql("CREATE SCHEMA case_drill")
        sql("SET LOCAL search_path TO case_drill, public")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            columns = inspect(conn).get_columns("operations_cases", schema="case_drill")
            assert {c["name"]: c["nullable"] for c in columns} == {
                c.name: c.nullable for c in OperationCase.__table__.columns
            }
            migration.downgrade()

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())
