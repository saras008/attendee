"""Mobile confirmations follow the current published cell, independent of presence."""

import asyncio
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, Employee, Office, PolicyNotice
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_matrix_publication import BASE, MONDAY, setup_week

TEAM = BASE + "/responses"
SELF = TEAM + "/me"


def test_mobile_response_revision_and_team_scope(client, seed, employee):
    site = employee["office_id"]
    actor = employee["headers"]
    admin = auth_headers(client)
    lead = _employee_with_account(
        client, seed, number="RESP-LEAD", roles=["squad_leader"], office_id=site
    )
    other = _employee_with_account(
        client, seed, number="RESP-OTHER", roles=["employee"], office_id=site
    )
    day, night, early = asyncio.run(setup_week(seed, employee, lead["id"]))
    week = {"week_start": MONDAY.isoformat(), "office_id": site}

    async def disable_weekly_limit():
        async with AsyncSession(engine) as db, db.begin():
            office = await db.get(Office, UUID(site))
            office.weekly_scheduled_minutes_limit = 0

    asyncio.run(disable_weekly_limit())

    def edit(person, ids):
        r = client.put(
            BASE + "/cell",
            headers=admin,
            json={
                "employee_id": person,
                "office_id": site,
                "work_date": week["week_start"],
                "shift_ids": ids,
                "expected_updated_at": version(),
            },
        )
        assert r.status_code == 200, r.text

    def version():
        return client.get(BASE, headers=admin, params=week).json()["updated_at"]

    def publish():
        r = client.post(
            BASE + "/publish", headers=admin, json={**week, "expected_updated_at": version()}
        )
        assert r.status_code == 200 and r.json()["status"] == "published", r.text

    def mine():
        r = client.get(SELF, headers=actor, params={"week_start": week["week_start"]})
        assert r.status_code == 200, r.text
        return r.json()["rows"]

    edit(employee["employee_id"], [day, night])
    edit(other["id"], [night])
    assert mine() == []
    publish()
    first, last = mine()
    assert first["status"] == last["status"] == "pending"
    assert last["crosses_midnight"] and last["work_date"] == week["week_start"]
    assert client.get(TEAM, headers=actor, params=week).status_code == 403
    body = {k: last[k] for k in ("shift_id", "cell_version", "cell_id")}
    body.update(status="read", expected_responded_at=None)
    assert client.post(SELF, headers=other["headers"], json=body).status_code == 409
    assert (
        client.post(SELF, headers=actor, json={**body, "employee_id": other["id"]}).status_code
        == 422
    )
    assert client.post(SELF, headers=actor, json={**body, "status": "issue"}).status_code == 422
    for status in ("read", "ready", "issue", "swap"):
        body.update(status=status, note="Perlu pengganti" if status in ("issue", "swap") else None)
        r = client.post(SELF, headers=actor, json=body)
        assert r.status_code == 200, r.text
        assert client.post(SELF, headers=actor, json=body).json() == r.json()
        body["expected_responded_at"] = r.json()["responded_at"]
    assert (
        client.post(
            SELF,
            headers=actor,
            json={**body, "status": "read", "note": None, "expected_responded_at": None},
        ).status_code
        == 409
    )
    team = client.get(TEAM, headers=lead["headers"], params=week)
    assert team.status_code == 200, team.text
    assert [item["status"] for item in team.json()] == ["pending", "swap"]
    assert other["id"] not in team.text
    edit(employee["employee_id"], [early, night])
    assert mine()[1]["status"] == "swap"
    publish()
    assert mine()[1]["status"] == "pending"
    assert client.post(SELF, headers=actor, json=body).status_code == 409

    async def evidence():
        async with AsyncSession(engine) as db:
            person = await db.get(Employee, UUID(employee["employee_id"]))
            assert not await db.scalar(
                select(AttendanceRecord.id).where(AttendanceRecord.employee_id == person.id)
            )
            notices = await db.scalars(
                select(PolicyNotice).where(
                    PolicyNotice.user_id == person.user_id, PolicyNotice.event.like("schedule:%")
                )
            )
            assert len(notices.all()) == 2

    asyncio.run(evidence())
