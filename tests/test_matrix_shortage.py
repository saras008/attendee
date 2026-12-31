"""Publication with vacancies requires a decision tied to the current shortages."""

import asyncio
from datetime import timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, EmployeeOffice, RosterPost
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_leave_api import _employee_with_account
from tests.test_matrix_publication import BASE, MOBILE, MONDAY, setup_week


async def prepare(seed, site, manager):
    async with AsyncSession(engine) as db, db.begin():
        org = seed["org"].id
        guards = [
            Employee(
                organization_id=org,
                employee_number=f"G-{i}",
                full_name=f"Guard {i}",
                permanent_manager_id=UUID(manager),
            )
            for i in range(19)
        ]
        post = RosterPost(organization_id=org, office_id=UUID(site), code="G", name="Critical Gate")
        db.add_all([post, *guards])
        await db.flush()
        db.add_all(
            [
                EmployeeOffice(
                    organization_id=org, employee_id=g.id, office_id=UUID(site), is_primary=True
                )
                for g in guards
            ]
        )
        return str(post.id), [str(g.id) for g in guards]


def test_eighteen_of_twenty_needs_an_independent_review_and_follow_up(client, seed, employee):
    admin = auth_headers(client)
    site = employee["office_id"]
    lead = _employee_with_account(
        client, seed, number="SHORT-LEAD", roles=["squad_leader"], office_id=site
    )
    other = _employee_with_account(
        client, seed, number="OTHER-LEAD", roles=["squad_leader"], office_id=site
    )
    pic = lead["headers"]
    _, night, _ = asyncio.run(setup_week(seed, employee, lead["id"]))
    post, guards = asyncio.run(prepare(seed, site, lead["id"]))
    people = [employee["employee_id"], *guards]
    week = {"office_id": site, "week_start": MONDAY.isoformat()}
    queue = BASE + "/exceptions/" + site

    def policy(count, critical=False):
        target = {
            "shift_id": night,
            "service_line": "security",
            "minimum_people": count,
            "critical": critical,
            "destination_id": post if critical else None,
        }
        r = client.put(BASE + "/policy/" + site, headers=admin, json={"staffing_targets": [target]})
        assert r.status_code == 200, r.text

    def matrix(actor=pic):
        r = client.get(BASE, headers=actor, params=week)
        assert r.status_code == 200, r.text
        return r.json()

    def schedule(workers):
        r = client.post(
            BASE + "/batch",
            headers=pic,
            json={
                "office_id": site,
                "preview": False,
                "weeks": [
                    {
                        "week_start": week["week_start"],
                        "expected_updated_at": matrix()["updated_at"],
                    }
                ],
                "cells": [
                    {
                        "employee_id": worker,
                        "shift_ids": [night],
                        "work_date": (MONDAY + timedelta(days=i)).isoformat(),
                    }
                    for worker in workers
                    for i in range(7)
                ],
            },
        )
        assert r.status_code == 200, r.text

    def publish(actor=pic, reason="Recruit relief guards", code=200):
        r = client.post(
            BASE + "/publish",
            headers=actor,
            json={**week, "expected_updated_at": matrix(actor)["updated_at"], "reason": reason},
        )
        assert r.status_code == code, r.text
        return r.json()

    def approve(request_id, code=200, reviewer=admin):
        r = client.post(
            queue + "/" + request_id,
            headers=reviewer,
            json={"approved": True, "reason": "Arrange additional night coverage"},
        )
        assert r.status_code == code, r.text

    def live():
        return client.get(
            MOBILE, headers=employee["headers"], params={"on_date": week["week_start"]}
        )

    schedule(people[:18])
    policy(1, True)
    assert matrix()["coverage"][0]["critical"]
    publish(code=422)
    publish(actor=admin, code=422)
    assert client.get(queue, headers=admin).json() == []
    policy(20)
    publish(reason="   ", code=422)
    initial = publish()
    assert initial["status"] == "pending_approval" and initial["published_at"] is None
    assert initial["request_id"] == publish()["request_id"]
    assert live().status_code == 404
    assert len(initial["shortages"]) == 7
    assert all(
        (item["scheduled"], item["required"], item["shortage"]) == (18, 20, 2)
        for item in initial["shortages"]
    )
    assert client.get(queue, headers=admin).json()[0]["shortages"] == initial["shortages"]
    policy(21)
    approve(initial["request_id"], 409)
    policy(20)
    approve(initial["request_id"])
    assert matrix()["follow_up"] == initial["shortages"]
    assert matrix(other["headers"])["follow_up"] == []
    assert client.get(queue, headers=admin).json()[0]["follow_up_status"] == "open"
    assert live().json()["shift_id"] == night
    schedule(people[18:19])
    revised = publish()
    assert revised["shortages"][0]["scheduled"] == 19
    assert matrix()["follow_up"] == initial["shortages"]
    schedule(people[19:])
    approve(revised["request_id"], 409)
    assert publish()["status"] == "published"
    assert matrix()["follow_up"] == []
    assert client.get(queue, headers=admin).json()[-1]["follow_up_status"] == "superseded"

    policy(22)
    edit = client.put(
        BASE + "/cell",
        headers=admin,
        json={
            "office_id": site,
            "employee_id": people[0],
            "work_date": week["week_start"],
            "shift_id": None,
            "expected_updated_at": matrix(admin)["updated_at"],
        },
    )
    assert edit.status_code == 200, edit.text
    request = publish(actor=admin)
    assert request["status"] == "pending_approval"
    approve(request["request_id"], 403)
    hr = secondary_headers(
        client, seed, email="independent-hr@primary.example.com", roles=["hr_admin"]
    )
    approve(request["request_id"], reviewer=hr)
    assert live().json()["is_off"]
