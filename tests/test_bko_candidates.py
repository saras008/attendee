import asyncio
from datetime import UTC, datetime, time, timedelta
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.entities import Employee, EmployeeOffice, Office, RosterPost, User
from app.permissions.dependencies import get_tenant_context
from app.roster.candidates import assess, candidates
from tests.conftest import auth_headers, engine
from tests.test_matrix_publication import BASE, MONDAY, setup_week
from tests.test_shifts_api import _create_office


def test_rank_reserves_and_recheck_draft(client, seed, employee):
    admin = auth_headers(client)
    org = seed["org"].id
    site = employee["office_id"]
    other = _create_office(client, admin, org)["id"]
    shift = asyncio.run(setup_week(seed, employee))[0]
    start = datetime.combine(MONDAY, time(7), tzinfo=UTC)
    payload = SimpleNamespace(
        duty_date=MONDAY,
        planned_start=start,
        planned_end=start + timedelta(hours=8),
        shift_id=UUID(shift),
        replaces_employee_id=None,
        replacement_employee_id=UUID(employee["employee_id"]),
    )

    async def prepare():
        async with AsyncSession(engine) as db, db.begin():
            post = RosterPost(organization_id=org, office_id=UUID(site), name="Gate", code="BKO")
            db.add(post)
            ids = []
            for i, where in enumerate([site, other, other, other]):
                e = Employee(organization_id=org, employee_number=f"BK-{i}", full_name=f"BKO {i}")
                db.add(e)
                await db.flush()
                db.add(
                    EmployeeOffice(
                        employee_id=e.id,
                        office_id=UUID(where),
                        organization_id=org,
                        is_primary=True,
                    )
                )
                ids.append(str(e.id))
            return post.id, ids

    post_id, ids = asyncio.run(prepare())

    def reserves(where, people):
        return client.put(
            BASE + "/policy/" + where, headers=admin, json={"reserve_employee_ids": people}
        )

    assert reserves(site, [ids[1]]).status_code == 422
    assert reserves(site, [employee["employee_id"]]).status_code == 200
    assert reserves(other, [ids[1]]).status_code == 200

    async def ranking(blocked=False):
        async with AsyncSession(engine) as db:
            ctx = await get_tenant_context(user=await db.get(User, seed["admin"].id), db=db)
            office = await db.get(Office, UUID(site))
            post = await db.get(RosterPost, post_id)
            rows = await candidates(db, ctx, office, post, payload)
            if blocked:
                with pytest.raises(ConflictError):
                    await assess(db, office, post, payload)
            else:
                assert (await assess(db, office, post, payload))["priority"] == 1
            return {str(r["employee_id"]): r["priority"] for r in rows}

    ranks = asyncio.run(ranking())
    assert [ranks[k] for k in [employee["employee_id"], *ids]] == [1, 2, 3, 4, 4]
    off = client.put(
        BASE + "/cell",
        headers=admin,
        json={
            "office_id": site,
            "employee_id": employee["employee_id"],
            "work_date": MONDAY.isoformat(),
            "shift_id": None,
        },
    )
    assert off.status_code == 200, off.text
    assert employee["employee_id"] not in asyncio.run(ranking(True))


def test_additional_relief_changes_requirement_once():
    from uuid import uuid4

    from app.phase6.dashboard_summary import site_run_stats

    now = datetime.now(UTC)
    shift = uuid4()
    row = {
        "shift_id": shift,
        "destination_id": uuid4(),
        "employee_id": uuid4(),
        "service_line": "security",
        "status": "present",
        "starts_at": now,
        "grace_minutes": 0,
    }
    policy = {
        "staffing_targets": [{"service_line": "security", "shift_id": shift, "minimum_people": 1}]
    }
    assert site_run_stats([row], policy, now)["need"] == 1
    extra = {**row, "employee_id": uuid4(), "additional_bko": True, "status": "not_checked_in"}
    for targets in (policy, {}):
        result = site_run_stats([row, extra], targets, now)
        assert (result["need"], result["filled"], result["shortfall"]) == (2, 1, 1)


def test_office_reader_and_lead_see_their_own_roster_scope(client, seed, employee):
    from tests.conftest import secondary_headers
    from tests.test_leave_api import _employee_with_account

    site = employee["office_id"]
    admin = auth_headers(client)
    other = _create_office(client, admin, seed["org"].id)["id"]
    coordinator = secondary_headers(
        client, seed, email="regional@primary.example.com", roles=["korlap"], office_id=other
    )
    lead = _employee_with_account(
        client, seed, number="LEAD-BKO", roles=["squad_leader"], office_id=site
    )
    worker = _employee_with_account(
        client, seed, number="TEAM-BKO", roles=["employee"], office_id=site, manager_id=lead["id"]
    )
    base = "/api/v1/roster"

    def offices(actor):
        r = client.get(base + "/bko/offices", headers=actor)
        assert r.status_code == 200, r.text
        return {o["id"] for o in r.json()}

    assert offices(coordinator) == {other}
    assert offices(lead["headers"]) == {site}
    assert offices(worker["headers"]) == set()
    for i, person in enumerate([employee["employee_id"], worker["id"]]):
        post = client.post(
            base + "/posts",
            headers=admin,
            json={"office_id": site, "name": f"Gate {i}", "code": f"BB{i}"},
        )
        assert post.status_code == 201, post.text
        r = client.post(
            base + "/assignments",
            headers=admin,
            json={
                "office_id": site,
                "post_id": post.json()["id"],
                "employee_id": person,
                "duty_date": "2037-06-01",
                "planned_start": "2037-06-01T08:00:00+07:00",
                "planned_end": "2037-06-01T16:00:00+07:00",
            },
        )
        assert r.status_code == 201, r.text

    def names(actor):
        r = client.get(base + "/assignments", headers=actor)
        assert r.status_code == 200, r.text
        return [row["employee_name"] for row in r.json()]

    assert names(coordinator) == []
    assert names(lead["headers"]) == names(worker["headers"]) == ["TEAM-BKO"]
    assert len(names(admin)) == 2
