import asyncio
from datetime import date, timedelta
from uuid import UUID, uuid4

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee
from app.phase6.site_performance import DEFAULTS, calculate
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_leave_api import _employee_with_account
from tests.test_phase6_api import _create_office

BASE = "/api/v1/admin/dashboard/performance/"


def test_weights_and_missing_data():
    for weights in DEFAULTS.values():
        assert sum(weights) == 100
        assert calculate(weights, [100] * 6) == 100
        assert calculate(weights, [100] * 5 + [None]) is None
        assert calculate(weights, [0] * 6) == 0


def test_verified_work_and_site_score(client, seed):
    admin = auth_headers(client)
    reviewer = secondary_headers(client, seed, email="reviewer6@example.com", roles=["hr_admin"])
    site = _create_office(client, admin, seed["org"].id)["id"]
    result = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=admin,
        json={
            "name": "Work test",
            "code": "TEST-MP",
            "user_ids": [],
            "contracts": [
                {
                    "office_id": site,
                    "service_line": "manpower",
                    "start_date": (date.today() - timedelta(days=7)).isoformat(),
                }
            ],
        },
    )
    assert result.status_code == 201, result.text
    members = [
        _employee_with_account(
            client, seed, number="WORK" + str(i), roles=["employee"], office_id=site
        )["id"]
        for i in range(2)
    ]

    async def assign():
        async with AsyncSession(engine) as db:
            await db.execute(
                update(Employee)
                .where(Employee.id.in_([UUID(i) for i in members]))
                .values(service_line="manpower")
            )
            await db.commit()

    asyncio.run(assign())
    url = BASE + site + "/outputs"
    response = client.get(url, headers=admin)
    assert response.status_code == 200, response.text
    form = response.json()
    target = {
        "task": "Sortir",
        "unit": "paket",
        "conditions": "normal",
        "members": members,
        "target": 1000,
        "contract_id": next(iter(form["contracts"])),
        "duty_date": form["day"],
    }
    assert client.post(url, headers=admin, json=target | {"target": 0}).status_code == 422
    assert (
        client.post(url, headers=admin, json=target | {"members": [str(uuid4())]}).status_code
        == 403
    )
    response = client.post(url, headers=admin, json=target)
    assert response.status_code == 201, response.text
    item = url + "/" + response.json()["id"]
    reported = {"action": "submit", "amount": 950, "reason": "Selesai", "revision": 1}
    assert client.post(item, headers=admin, json=reported).json()["percent"] is None
    decision = {"action": "verify", "amount": 10, "reason": "Rusak", "revision": 2}
    assert client.post(item, headers=admin, json=decision).status_code == 403
    assert client.post(item, headers=reviewer, json=decision).json()["percent"] == 94
    assert client.post(item, headers=reviewer, json=decision).status_code == 409
    fix = client.post(
        item, headers=admin, json=reported | {"action": "correct", "revision": 3, "amount": 960}
    )
    assert fix.json()["accepted"] is None and len(fix.json()["history"]) == 3
    score = BASE + site + "/score?service_line=manpower"
    outside = (date.today() - timedelta(days=14)).isoformat()
    assert (
        client.get(
            score, params={"day": outside, "service_line": "manpower"}, headers=admin
        ).status_code
        == 403
    )
    policy = {
        "kind": "weights",
        "effective": form["day"],
        "values": [20, 10, 20, 20, 20, 9],
        "source": "SOP-1",
    }
    assert client.post(score, headers=admin, json=policy).status_code == 422
    policy["values"][-1] = 10
    assert client.post(score, headers=admin, json=policy).status_code == 201
    assert client.post(score, headers=admin, json=policy).status_code == 409
    result = client.post(
        score,
        headers=admin,
        json=policy | {"kind": "measurement", "values": [100, 80, 94, 100, None, 90]},
    )
    assert result.status_code == 201, result.text
    assert result.json()["score"] is None
    assert client.get(score, headers=admin).json()["measurement"]["weights"] == policy["values"]
