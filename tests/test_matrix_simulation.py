"""Scheduling simulations are scoped recommendations, never a draft or publication."""

import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import LeaveAbsence
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_matrix_publication import BASE, MOBILE, MONDAY, setup_week


def target(client, admin, site, shift, count=1):
    result = client.put(
        f"{BASE}/policy/{site}",
        headers=admin,
        json={
            "require_weekly_limit_approval": True,
            "staffing_targets": [
                {"minimum_people": count, "service_line": "security", "shift_id": shift}
            ],
        },
    )
    assert result.status_code == 200, result.text


def scenarios(client, actor, week, version, *, status=200, **fields):
    response = client.post(
        BASE + "/simulate", headers=actor, json={**week, "expected_updated_at": version, **fields}
    )
    assert response.status_code == status, response.text
    if status == 200:
        rows = response.json()["scenarios"]
        assert len(rows) == 2 and len({item["name"] for item in rows}) == 2
        return rows


def test_simulation_remains_private_after_approval_and_revisions(client, seed, employee):
    site = employee["office_id"]
    person = employee["employee_id"]
    lead = _employee_with_account(
        client, seed, number="SIM-LEAD", roles=["squad_leader"], office_id=site
    )
    outsider = _employee_with_account(
        client, seed, number="SIM-OTHER", roles=["employee"], office_id=site
    )
    pic = lead["headers"]
    admin = auth_headers(client)
    day, night, _ = asyncio.run(setup_week(seed, employee, lead["id"]))
    target(client, admin, site, night, 2)
    week = {"office_id": site, "week_start": MONDAY.isoformat()}

    def view():
        r = client.get(BASE, headers=pic, params=week)
        assert r.status_code == 200, r.text
        return r.json()

    def edit(offset, shift):
        r = client.put(
            BASE + "/cell",
            headers=pic,
            json={
                "office_id": site,
                "employee_id": person,
                "work_date": (MONDAY + timedelta(days=offset)).isoformat(),
                "shift_id": shift,
                "expected_updated_at": view()["updated_at"],
            },
        )
        assert r.status_code == 200, r.text

    assert client.post(BASE + "/simulate", headers=pic, json=week).status_code == 422
    scenarios(
        client,
        pic,
        week,
        None,
        status=422,
        preferences=[{"employee_id": outsider["id"], "shift_id": night}],
    )
    scenarios(client, pic, week, None, status=403, overtime_rate=60000)
    scenarios(client, employee["headers"], week, None, status=403)
    for item in scenarios(client, pic, week, None):
        assert item["required"] == 14 and item["filled"] == item["shortage"] == 7
        assert item["estimated_cost"] is None and item["bko"] == 0
        assert len(item["rows"]) == 7
        assert outsider["id"] not in str(item) and "SIM-OTHER" not in str(item)
        for row in item["rows"]:
            assert row["shift_id"] == night and row["shortage"] == 1 and row["reasons"]
            assert [pick["employee_id"] for pick in row["picks"]] == [person]
            assert row["picks"][0]["reason"] and not row["picks"][0]["alternative"]
    assert view()["updated_at"] is None

    edit(0, night)
    edit(1, night)
    edit(2, None)
    draft = view()
    pending = client.post(
        BASE + "/publish",
        headers=pic,
        json={
            **week,
            "reason": "Support night coverage",
            "expected_updated_at": draft["updated_at"],
        },
    )
    assert pending.status_code == 200, pending.text

    def responses():
        report = client.get(BASE + "/responses", headers=pic, params=week)
        assert report.status_code == 200, report.text
        return report.json()

    assert responses() == []
    request_id = pending.json()["request_id"]
    approved = client.post(
        f"{BASE}/exceptions/{site}/{request_id}",
        headers=admin,
        json={"approved": True, "reason": "Confirmed additional night hours"},
    )
    assert approved.status_code == 200, approved.text
    slots = responses()
    assert len(slots) == 2
    assert all(s["employee_id"] == person and s["status"] == "pending" for s in slots)
    answer = {k: slots[0][k] for k in ("cell_id", "cell_version", "shift_id")}
    answer.update(status="ready", expected_responded_at=None)
    result = client.post(BASE + "/responses/me", headers=employee["headers"], json=answer)
    assert result.status_code == 200, result.text
    published = view()
    assert published["status"] == "published"
    scenarios(client, pic, week, draft["updated_at"], status=409)
    for item in scenarios(client, pic, week, published["updated_at"]):
        assert item["filled"] == 6 and item["shortage"] == 8
        assert item["rows"][2]["filled"] == 0 and item["rows"][2]["reasons"]
    assert view() == published
    edit(0, day)
    revision = view()
    scenarios(client, pic, week, published["updated_at"], status=409)
    for item in scenarios(client, pic, week, revision["updated_at"]):
        assert item["rows"][0]["shortage"] == 2
    assert view() == revision
    assert [s["status"] for s in responses()] == ["ready", "pending"]
    assert (
        client.get(
            MOBILE, headers=employee["headers"], params={"on_date": week["week_start"]}
        ).json()["shift_id"]
        == night
    )


def test_preference_and_fairness_costs_and_previous_night(client, seed, employee):
    site = employee["office_id"]
    admin = auth_headers(client)
    person = employee["employee_id"]
    other = _employee_with_account(
        client, seed, number="A-SIM-OTHER", roles=["employee"], office_id=site
    )
    _, night, early = asyncio.run(setup_week(seed, employee))
    week = {"office_id": site, "week_start": MONDAY.isoformat()}
    target(client, admin, site, night)
    preferred, fair = scenarios(
        client,
        admin,
        week,
        None,
        overtime_rate=60000,
        preferences=[{"employee_id": person, "shift_id": night}],
    )
    for item in (preferred, fair):
        assert item["filled"] == 7 and item["shortage"] == 0
        assert item["estimated_cost"] == item["overtime_minutes"] * 1000 > 0
        assert item["rows"][0]["picks"][0]["alternative"]
    assert preferred["rows"][0]["picks"][0]["employee_id"] == person
    assert fair["rows"][0]["picks"][0]["employee_id"] == other["id"]
    assert preferred["estimated_cost"] >= fair["estimated_cost"]

    previous = client.put(
        BASE + "/cell",
        headers=admin,
        json={
            "office_id": site,
            "work_date": (MONDAY - timedelta(days=1)).isoformat(),
            "employee_id": person,
            "shift_id": night,
        },
    )
    assert previous.status_code == 200, previous.text

    async def approved_leave():
        tuesday = MONDAY + timedelta(days=1)
        async with AsyncSession(engine) as db, db.begin():
            for worker in (person, other["id"]):
                db.add(
                    LeaveAbsence(
                        organization_id=seed["org"].id,
                        employee_id=UUID(worker),
                        start_date=tuesday,
                        end_date=tuesday,
                        status="approved",
                    )
                )

    asyncio.run(approved_leave())
    target(client, admin, site, early)
    for item in scenarios(
        client, admin, week, None, preferences=[{"employee_id": person, "shift_id": early}]
    ):
        assert item["estimated_cost"] is None
        assert item["conflicts"] >= 1
        unavailable = item["rows"][1]
        assert unavailable["shortage"] == 1 and not unavailable["picks"] and unavailable["reasons"]
        pick = item["rows"][0]["picks"][0]
        assert pick["employee_id"] == other["id"] and not pick["alternative"]
    assert client.get(BASE, headers=admin, params=week).json()["updated_at"] is None
