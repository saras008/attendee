"""Editing draft weeks must never change what a worker sees."""

import asyncio
from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    CleaningArea,
    CleaningAreaAssignment,
    Employee,
    RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_matrix_publication import BASE, MOBILE, MONDAY, setup_week


def test_preview_paste_undo_and_redo_across_weeks(client, seed, employee):
    site = employee["office_id"]
    lead = _employee_with_account(
        client, seed, number="BATCH-1", roles=["squad_leader"], office_id=site
    )
    outsider = _employee_with_account(
        client, seed, number="BATCH-2", roles=["employee"], office_id=site
    )
    day, night, early = asyncio.run(setup_week(seed, employee, lead["id"]))
    headers = lead["headers"]
    weeks = [(MONDAY + timedelta(days=n)).isoformat() for n in (0, 7)]
    policy = {
        "staffing_targets": [{"shift_id": night, "minimum_people": 2, "service_line": "security"}]
    }

    def view(i=0, **filters):
        r = client.get(
            BASE, headers=headers, params={"office_id": site, "week_start": weeks[i], **filters}
        )
        assert r.status_code == 200, r.text
        return r.json()

    def cell(offset, ids):
        return {
            "employee_id": employee["employee_id"],
            "work_date": (MONDAY + timedelta(days=offset)).isoformat(),
            "shift_ids": ids,
        }

    def send(cells, versions, preview=False, code=200):
        r = client.post(
            BASE + "/batch",
            headers=headers,
            json={
                "office_id": site,
                "preview": preview,
                "cells": cells,
                "weeks": [
                    {"week_start": week, "expected_updated_at": version}
                    for week, version in zip(weeks, versions, strict=False)
                ],
            },
        )
        assert r.status_code == code, r.text
        return r.json()

    send([cell(0, [day]), cell(1, [])], [None])
    r = client.post(
        BASE + "/publish",
        headers=headers,
        json={
            "office_id": site,
            "week_start": weeks[0],
            "expected_updated_at": view()["updated_at"],
        },
    )
    assert r.status_code == 200, r.text
    result = client.put(f"{BASE}/policy/{site}", headers=auth_headers(client), json=policy)
    assert result.status_code == 200, result.text

    original = view()
    assert original["status"] == "published"
    versions = [original["updated_at"], None]
    paste = [cell(0, []), cell(1, [night]), cell(6, [night]), cell(7, [day])]
    send([*paste[:-1], cell(7, [early])], versions, code=422)
    send([*paste, {**cell(8, [day]), "employee_id": outsider["id"]}], versions, code=404)
    preview = send(paste, versions, True)
    assert preview["changed"] == 4
    assert view()["updated_at"] == versions[0] and view(1)["updated_at"] is None
    applied = send(paste, versions)
    assert applied["before"] == [cell(0, [day]), cell(1, []), cell(6, None), cell(7, None)]
    current = view()
    row = current["rows"][0]
    assert row["total_minutes"] == 960 and row["overtime_minutes"] == 360
    target = view(search="missing")["coverage"][1]
    assert (target["scheduled"], target["required"], target["shortage"]) == (1, 2, 1)

    def live():
        return client.get(MOBILE, headers=employee["headers"], params={"on_date": weeks[0]}).json()[
            "shift_id"
        ]

    assert live() == day
    send(applied["before"], [current["updated_at"], None], code=409)
    assert view()["updated_at"] == current["updated_at"]
    undo = send(applied["before"], [week["updated_at"] for week in applied["weeks"]])
    assert view()["rows"] == original["rows"]
    assert view()["status"] == "published"
    assert view(1)["rows"][0]["total_minutes"] == 0
    send(undo["before"], [week["updated_at"] for week in undo["weeks"]])
    assert view()["rows"] == current["rows"]
    assert live() == day


def test_destination_scopes_for_roster_posts_and_cleaning_areas(client, seed, employee):
    site = employee["office_id"]
    admin = auth_headers(client)

    def account(number, role="employee"):
        return _employee_with_account(client, seed, number=number, roles=[role], office_id=site)

    lead = account("GATE-LEAD", "squad_leader")
    other = account("OTHER-TEAM")
    cleaner = account("CLEANER")
    supervisor = account("CLEAN-LEAD", "supervisor")
    day, _, _ = asyncio.run(setup_week(seed, employee, lead["id"]))
    workers = [employee["employee_id"], other["id"], cleaner["id"]]
    week = {"office_id": site, "week_start": MONDAY.isoformat()}
    inserted = client.post(
        BASE + "/batch",
        headers=admin,
        json={
            "office_id": site,
            "weeks": [{"week_start": week["week_start"], "expected_updated_at": None}],
            "preview": False,
            "cells": [
                {"employee_id": person, "work_date": week["week_start"], "shift_ids": [day]}
                for person in workers
            ],
        },
    )
    assert inserted.status_code == 200, inserted.text

    async def assignments():
        async with AsyncSession(engine) as db, db.begin():
            boss = await db.get(Employee, UUID(supervisor["id"]))
            worker = await db.get(Employee, UUID(cleaner["id"]))
            boss.service_line = worker.service_line = "cleaning"
            worker.manager_id = boss.id
            common = {"organization_id": seed["org"].id, "office_id": UUID(site)}
            actor = seed["admin"].id
            gate = RosterPost(**common, code="G", name="Gate")
            desk = RosterPost(**common, code="D", name="Desk", service_line="cleaning")
            lobby = CleaningArea(**common, code="L", name="Lobby", created_by=actor)
            db.add_all([gate, desk, lobby])
            await db.flush()
            start = datetime.combine(MONDAY, time(7), tzinfo=UTC)
            windows = {"planned_start": start, "planned_end": start + timedelta(hours=8)}
            for person in workers:
                post = desk if person == cleaner["id"] else gate
                duty = RosterAssignment(
                    **common,
                    **windows,
                    employee_id=UUID(person),
                    post_id=post.id,
                    duty_date=MONDAY,
                    shift_id=UUID(day),
                    service_line=post.service_line,
                )
                db.add(duty)
                await db.flush()
                if post is desk:
                    db.add(
                        CleaningAreaAssignment(
                            **common,
                            **windows,
                            cleaning_area_id=lobby.id,
                            roster_assignment_id=duty.id,
                            created_by=actor,
                        )
                    )
            return str(gate.id), str(lobby.id)

    gate, lobby = asyncio.run(assignments())
    targets = [
        {"service_line": line, "destination_id": dest, "shift_id": day, "minimum_people": 2}
        for line, dest in (("security", gate), ("cleaning", lobby))
    ]
    policy = client.put(BASE + "/policy/" + site, headers=admin, json={"staffing_targets": targets})
    assert policy.status_code == 200, policy.text

    def matrix(headers, dest, status=200, **filters):
        response = client.get(
            BASE, headers=headers, params={**week, "destination_id": dest, **filters}
        )
        assert response.status_code == status, response.text
        return response.json()

    for actor, dest, hidden, person in [
        (lead, gate, lobby, workers[0]),
        (supervisor, lobby, gate, workers[2]),
    ]:
        headers = actor["headers"]
        view = matrix(headers, dest)
        assert [row["employee_id"] for row in view["rows"]] == [person]
        assert [item["id"] for item in view["destinations"]] == [dest]
        assert len(view["coverage"]) == 7
        assert {item["destination_id"] for item in view["coverage"]} == {dest}
        assert view["coverage"][0]["scheduled"] == view["coverage"][0]["shortage"] == 1
        assert view["coverage"][1]["scheduled"] == 0
        matrix(headers, hidden, 404)
        assert (
            matrix(headers, dest, week_start=(MONDAY + timedelta(days=7)).isoformat())["total"] == 0
        )
    matrix(admin, str(uuid4()), 404)
    all_guards = matrix(admin, gate, page_size=1)
    assert all_guards["total"] == 2
    assert all_guards["coverage"][0]["scheduled"] == 2
    assert all_guards["coverage"][0]["shortage"] == 0

    # Site-wide minima include people already needed at posts and areas.
    targets.extend([{**t, "destination_id": None, "minimum_people": 3} for t in targets])
    policy = client.put(BASE + "/policy/" + site, headers=admin, json={"staffing_targets": targets})
    assert policy.status_code == 200, policy.text
    for actor, visible, hidden in [(lead, "Gate", "Lobby"), (supervisor, "Lobby", "Gate")]:
        result = client.post(
            BASE + "/simulate",
            headers=actor["headers"],
            json={**week, "expected_updated_at": all_guards["updated_at"]},
        )
        assert result.status_code == 200, result.text
        for scenario in result.json()["scenarios"]:
            assert scenario["required"] == 3 * 7
            destinations = {r["destination_name"] for r in scenario["rows"]}
            assert visible in destinations and hidden not in destinations
            assert other["id"] not in str(scenario)
