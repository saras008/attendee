"""A swap becomes effective only after two matching responses and independent review."""

import asyncio
from datetime import timedelta
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import LeaveAbsence
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_matrix_publication import BASE, MONDAY, setup_week

SWAPS = BASE + "/swaps"


@pytest.mark.parametrize("conflict", ["leave", "revision", None])
def test_shift_exchange(client, seed, employee, conflict):
    site = employee["office_id"]
    me = employee["headers"]
    admin = auth_headers(client)

    def account(number, manager=None):
        return _employee_with_account(
            client,
            seed,
            number=number,
            roles=["employee" if manager else "squad_leader"],
            office_id=site,
            manager_id=manager,
        )

    lead = account("SW-LEAD")
    other = account("SW-SECOND")
    peer = account("SW-PEER", lead["id"])
    day, night, early = asyncio.run(setup_week(seed, employee, lead["id"]))
    week = {"office_id": site, "week_start": MONDAY.isoformat()}

    def edit(person, sid, offset=0):
        version = client.get(BASE, headers=admin, params=week).json()["updated_at"]
        r = client.put(
            BASE + "/cell",
            headers=admin,
            json={
                "employee_id": person,
                "office_id": site,
                "shift_id": sid,
                "work_date": (MONDAY + timedelta(days=offset)).isoformat(),
                "expected_updated_at": version,
            },
        )
        assert r.status_code == 200, r.text

    edit(employee["employee_id"], night)
    edit(peer["id"], day)
    r = client.post(BASE + "/publish", headers=admin, json=week)
    assert r.status_code == 200 and r.json()["status"] == "published", r.text

    def slot(actor):
        r = client.get(
            BASE + "/responses/me", headers=actor, params={"week_start": MONDAY.isoformat()}
        )
        row = r.json()["rows"][0]
        return {k: row[k] for k in ("cell_id", "cell_version", "shift_id")}

    a, b = slot(me), slot(peer["headers"])
    body = {**a, "peer_number": "SW-SECOND", "reason": "Bentrok acara keluarga"}
    assert client.post(SWAPS, headers=me, json=body).status_code == 422
    body["peer_number"] = "SW-PEER"
    r = client.post(SWAPS, headers=me, json=body)
    assert r.status_code == 200, r.text
    assert client.post(SWAPS, headers=me, json=body).status_code == 409
    url = SWAPS + "/" + r.json()["id"]
    approve = {"approve": True, "note": "Sudah diperiksa"}
    assert client.post(url + "/review", headers=lead["headers"], json=approve).status_code == 409
    assert (
        client.post(
            url + "/reply", headers=other["headers"], json={"approve": True, "slot": b}
        ).status_code
        == 404
    )
    r = client.post(url + "/reply", headers=peer["headers"], json={"approve": True, "slot": b})
    assert r.status_code == 200 and r.json()["status"] == "pending_requester", r.text
    r = client.post(url + "/reply", headers=me, json={"approve": True})
    assert r.status_code == 200 and r.json()["status"] == "pending_supervisor", r.text
    assert client.get(SWAPS, headers=other["headers"], params=week).json() == []
    assert client.post(url + "/review", headers=other["headers"], json=approve).status_code == 403
    assert client.get(SWAPS, headers=lead["headers"], params=week).json()[0]["can_decide"]
    assert slot(me) == a and slot(peer["headers"]) == b
    if conflict == "leave":

        async def leave():
            async with AsyncSession(engine) as db, db.begin():
                db.add(
                    LeaveAbsence(
                        organization_id=seed["org"].id,
                        employee_id=UUID(peer["id"]),
                        start_date=MONDAY,
                        end_date=MONDAY,
                        status="approved",
                    )
                )

        asyncio.run(leave())
    if conflict == "revision":
        edit(peer["id"], early, 2)
    r = client.post(url + "/review", headers=lead["headers"], json=approve)
    assert r.status_code == 200, r.text
    if conflict:
        assert r.json()["status"] == "invalidated", r.text
        assert slot(me) == a and slot(peer["headers"]) == b
    else:
        assert r.json()["status"] == "published", r.text
        assert slot(me)["shift_id"] == day
        assert slot(peer["headers"])["shift_id"] == night
    assert client.post(url + "/review", headers=lead["headers"], json=approve).status_code == 409
