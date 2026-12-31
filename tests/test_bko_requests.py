"""A proposed BKO never counts as a staffed post until authorization succeeds."""

import asyncio
from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, PolicyNotice
from app.roster import bko_api
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_leave_api import _employee_with_account
from tests.test_shifts_api import _create, _create_office

BASE = "/api/v1/roster"
BKO = BASE + "/bko"
QUEUE = BKO + "/requests"


def test_cross_site_emergency_overtime_replacement_and_additional(
    client, seed, employee, monkeypatch
):
    admin = auth_headers(client)
    dest = employee["office_id"]
    org = seed["org"].id
    origin = _create_office(client, admin, org)["id"]

    def worker(number, office):
        return _employee_with_account(
            client, seed, number=number, roles=["employee"], office_id=office
        )["id"]

    relief = worker("BKO-RELIEF", origin)
    local = worker("BKO-LOCAL", dest)

    def reviewer(name, role, office=None):
        return secondary_headers(
            client, seed, email=name + "@primary.example.com", roles=[role], office_id=office
        )

    source = reviewer("origin", "office_admin", origin)
    target = reviewer("destination", "office_admin", dest)
    hr = reviewer("bko-hr", "hr_admin")
    assert (
        client.patch(
            f"/api/v1/offices/{origin}", headers=admin, json={"weekly_scheduled_minutes_limit": 300}
        ).status_code
        == 200
    )
    shift = _create(client, dest, admin)
    post = client.post(
        BASE + "/posts", headers=admin, json={"office_id": dest, "name": "Gate", "code": "GT"}
    ).json()
    window = {
        "office_id": dest,
        "post_id": post["id"],
        "duty_date": "2037-06-01",
        "shift_id": shift["id"],
        "planned_start": "2037-06-01T07:00:00+07:00",
        "planned_end": "2037-06-01T15:00:00+07:00",
    }
    assigned = client.post(
        BASE + "/assignments",
        headers=admin,
        json={**window, "employee_id": employee["employee_id"]},
    )
    assert assigned.status_code == 201, assigned.text

    def roster():
        return client.get(BASE + "/assignments", headers=admin, params={"office_id": dest}).json()

    original = assigned.json()["id"]
    replacing = {
        **window,
        "replaces_employee_id": employee["employee_id"],
        "assignment_id": original,
    }
    options = client.post(BKO + "/candidates", headers=admin, json=replacing)
    assert options.status_code == 200, options.text
    assert [r["employee_id"] for r in options.json()] == [local, relief]
    assert options.json()[-1]["priority"] == 5
    payload = {
        **replacing,
        "kind": "replacement",
        "replacement_employee_id": relief,
        "emergency": True,
        "reason": "Unexpected absence",
        "idempotency_key": "replace-emergency-1",
    }
    legacy = {k: v for k, v in payload.items() if k not in ("assignment_id", "kind", "emergency")}
    assert client.post(BKO, headers=admin, json=legacy).status_code == 409
    assert client.post(QUEUE, headers=target, json=payload).status_code == 403
    result = client.post(QUEUE, headers=admin, json=payload)
    assert result.status_code == 200, result.text
    proposal = result.json()
    assert proposal["status"] == "origin" and proposal["needed_delta"] == 0
    assert proposal["overtime_minutes"] > 0 and proposal["cross_site"]
    assert client.post(QUEUE, headers=admin, json=payload).json()["id"] == proposal["id"]
    assert client.get(QUEUE, headers=source, params={"office_id": origin}).json()[0]["can_decide"]
    assert (
        client.get(QUEUE, headers=employee["headers"], params={"office_id": dest}).status_code
        == 403
    )

    def decision(actor, step, expected, key=proposal["id"], status=200):
        response = client.post(
            f"{QUEUE}/{key}/decision",
            headers=actor,
            json={
                "expected_status": step,
                "approved": True,
                "reason": "Checked staffing and hours",
            },
        )
        assert response.status_code == status, response.text
        if expected:
            assert response.json()["status"] == expected
            return response.json()

    decision(admin, "origin", None, status=403)
    decision(target, "origin", None, status=403)
    decision(source, "origin", "destination")
    decision(source, "origin", None, status=409)
    decision(target, "destination", "overtime")
    decision(target, "overtime", None, status=403)
    decision(hr, "overtime", "emergency")
    assert [r["employee_id"] for r in roster()] == [employee["employee_id"]]
    activation = decision(target, "emergency", "review")
    assert activation["bko_id"] and len(activation["history"]) == 4
    assert all(event["response_seconds"] >= 0 for event in activation["history"])
    assert [r["employee_id"] for r in roster() if r["status"] == "assigned"] == [relief]
    decision(hr, "review", None, status=403)

    async def notified():
        async with AsyncSession(engine) as db:
            return await db.scalar(
                select(PolicyNotice.id)
                .join(Employee, Employee.user_id == PolicyNotice.user_id)
                .where(
                    Employee.id == UUID(relief),
                    PolicyNotice.event == f"bko:{proposal['id']}:review",
                )
            )

    assert asyncio.run(notified())
    extra = {
        **window,
        "kind": "additional",
        "emergency": False,
        "replacement_employee_id": local,
        "reason": "Extra coverage",
        "idempotency_key": "add-coverage-1",
    }
    assert (
        client.post(
            QUEUE, headers=admin, json={**extra, "replacement_employee_id": relief}
        ).status_code
        == 409
    )
    added = client.post(QUEUE, headers=admin, json=extra)
    assert added.status_code == 200, added.text
    assert added.json()["needed_delta"] == 1
    decision(target, "destination", "active", added.json()["id"])
    assert {r["employee_id"] for r in roster() if r["status"] == "assigned"} == {relief, local}

    class AfterDuty(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2037, 6, 2, tzinfo=tz)

    monkeypatch.setattr(bko_api, "datetime", AfterDuty)
    decision(hr, "review", "active")
