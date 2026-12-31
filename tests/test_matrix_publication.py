"""Ticket 38: a revision remains private until its current authorized publication."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import date, time, timedelta
from threading import Barrier
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, Office, Shift
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account

BASE = "/api/v1/shift-matrix"
MOBILE = "/api/v1/employees/me/shift/current"
MONDAY = date(2037, 6, 1)


async def setup_week(seed, employee, manager=None):
    async with AsyncSession(engine) as db, db.begin():
        site = await db.get(Office, UUID(employee["office_id"]))
        site.weekly_scheduled_minutes_limit = 600
        site.scheduling_policy = {"require_weekly_limit_approval": True}
        worker = await db.get(Employee, UUID(employee["employee_id"]))
        worker.manager_id = UUID(manager) if manager else None
        shifts = [
            Shift(
                organization_id=seed["org"].id,
                office_id=site.id,
                name=name,
                code=name,
                start_time=time(first),
                end_time=time(last),
                crosses_midnight=last < first,
            )
            for name, first, last in (("Day", 14, 22), ("Night", 22, 6), ("Early", 5, 13))
        ]
        db.add_all(shifts)
        await db.flush()
        return [str(shift.id) for shift in shifts]


def test_hr_rechecks_version_team_and_overnight_hours_before_publication(client, seed, employee):
    site = employee["office_id"]
    person = employee["employee_id"]
    admin = auth_headers(client)
    lead = _employee_with_account(
        client, seed, number="DANRU-1", roles=["squad_leader"], office_id=site
    )
    outsider = _employee_with_account(
        client, seed, number="OTHER-1", roles=["employee"], office_id=site
    )
    pic = lead["headers"]
    day, night, _ = asyncio.run(setup_week(seed, employee, lead["id"]))
    week = {"office_id": site, "week_start": MONDAY.isoformat()}
    queue = BASE + "/exceptions/" + site

    def matrix(actor):
        response = client.get(BASE, headers=actor, params=week)
        assert response.status_code == 200, response.text
        return response.json()

    def edit(actor, target, ids):
        result = client.put(
            BASE + "/cell",
            headers=actor,
            json={
                "office_id": site,
                "employee_id": target,
                "work_date": MONDAY.isoformat(),
                "shift_ids": ids,
                "expected_updated_at": matrix(actor)["updated_at"],
            },
        )
        assert result.status_code == 200, result.text

    def publish():
        result = client.post(
            BASE + "/publish",
            headers=pic,
            json={
                **week,
                "expected_updated_at": matrix(pic)["updated_at"],
                "reason": "Operational coverage",
            },
        )
        assert result.status_code == 200, result.text
        return result.json()

    def live(actor=employee["headers"]):
        return client.get(MOBILE, headers=actor, params={"on_date": MONDAY.isoformat()})

    def approve(key):
        return client.post(
            queue + "/" + key,
            headers=admin,
            json={"approved": True, "reason": "Checked the duty roster"},
        )

    edit(admin, outsider["id"], [night])
    edit(pic, person, [day])
    assert publish()["status"] == "published"
    assert live().json()["shift_id"] == day
    assert live(outsider["headers"]).status_code == 404
    edit(pic, person, [day, night])
    assert client.post(BASE + "/publish", headers=pic, json=week).status_code == 409
    first = publish()
    assert first["status"] == "pending_approval"
    assert publish()["request_id"] == first["request_id"]
    assert live().json()["additional_shifts"] == []
    edit(pic, person, [night])
    assert approve(first["request_id"]).status_code == 409
    assert client.get(queue, headers=admin).json()[0]["stale"]
    assert live().json()["shift_id"] == day

    edit(pic, person, [day, night])
    second = publish()

    async def reassign(manager):
        async with AsyncSession(engine) as db, db.begin():
            row = await db.get(Employee, UUID(person))
            row.manager_id = manager

    asyncio.run(reassign(None))
    assert approve(second["request_id"]).status_code == 409
    assert live().json()["additional_shifts"] == []
    asyncio.run(reassign(UUID(lead["id"])))
    ready = Barrier(2)

    def decide(_):
        ready.wait(timeout=10)
        return approve(second["request_id"]).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(decide, range(2))) == [200, 409]
    current = live().json()
    assert current["shift_id"] == day
    assert current["additional_shifts"][0]["shift_id"] == night
    assert current["additional_shifts"][0]["crosses_midnight"]
    assert live(outsider["headers"]).status_code == 404
    assert matrix(admin)["affected_employees"] == 1
    edit(pic, person, [])
    assert live().json()["additional_shifts"][0]["shift_id"] == night
    assert publish()["status"] == "published"
    assert live().json()["is_off"] and live().json()["additional_shifts"] == []


def test_publication_revalidates_overnight_boundary_and_started_duty(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    day, night, early = asyncio.run(setup_week(seed, employee))

    def edit(workday, shift):
        return client.put(
            BASE + "/cell",
            headers=admin,
            json={
                "office_id": site,
                "employee_id": employee["employee_id"],
                "work_date": workday.isoformat(),
                "shift_id": shift,
            },
        )

    def publish(workday):
        week = {
            "office_id": site,
            "week_start": (workday - timedelta(days=workday.weekday())).isoformat(),
        }
        view = client.get(BASE, headers=admin, params=week).json()
        return client.post(
            BASE + "/publish",
            headers=admin,
            json={**week, "expected_updated_at": view["updated_at"]},
        )

    sunday = MONDAY - timedelta(days=1)
    assert edit(sunday, night).status_code == 200
    assert publish(sunday).status_code == 200
    # The next week's editor can see the OFF draft, but publication must
    # still check the overnight duty that is live on mobile.
    assert edit(sunday, None).status_code == 200
    assert edit(MONDAY, early).status_code == 200
    assert publish(MONDAY).status_code == 422
    assert (
        client.get(
            MOBILE, headers=employee["headers"], params={"on_date": MONDAY.isoformat()}
        ).status_code
        == 404
    )
    past = date(2020, 6, 1)
    assert edit(past, day).status_code == 200
    assert publish(past).status_code == 200
    assert edit(past, None).status_code == 200
    assert publish(past).status_code == 409
    assert (
        client.get(
            MOBILE, headers=employee["headers"], params={"on_date": past.isoformat()}
        ).json()["shift_id"]
        == day
    )
