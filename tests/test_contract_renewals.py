import asyncio
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import PolicyNotice
from app.site_clients import terms
from app.site_clients.lifecycle import queue_renewals
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_client_portal import _client_account


def test_contract_end_and_renewal(client, seed, employee, monkeypatch):
    now = datetime.now(UTC)
    today = now.astimezone(ZoneInfo("Asia/Jakarta")).date()
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="hr72@example.com", roles=["hr_admin"])
    other = secondary_headers(
        client,
        seed,
        email="other72@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    site = {"id": employee["office_id"]}
    viewer, user = _client_account(client, seed, site, "viewer72@example.com")
    start = today - timedelta(days=15)
    end = today + timedelta(days=7)
    customer = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=admin,
        json={
            "code": "EXP72",
            "name": "Contract test",
            "user_ids": [user],
            "contracts": [
                {
                    "service_line": "security",
                    "office_id": site["id"],
                    "start_date": str(start),
                    "end_date": str(end),
                }
            ],
        },
    )
    assert customer.status_code == 201, customer.text
    key = customer.json()["contracts"][0]["id"]
    root = "/api/v1/contract-renewals/"
    url = root + key
    assert client.get(url, headers=other).status_code == 403
    assert client.get(url, headers=viewer).status_code == 403
    assert client.get(url, headers=hr).json()["reminders"] == [120, 90, 60, 30, 14, 7]

    from tests.test_site_clients_api import URL

    assert (
        client.patch(
            URL + "/" + site["id"],
            headers=admin,
            json={"contract_end_date": str(end + timedelta(days=20))},
        ).status_code
        == 409
    )

    async def tick():
        async with AsyncSession(engine) as db:
            from uuid import UUID

            from app.driver.reminders import contract_expiry
            from app.models.entities import ClientServiceContract

            contract = await db.get(ClientServiceContract, UUID(key))
            driver = ClientServiceContract(
                organization_id=contract.organization_id,
                client_company_id=contract.client_company_id,
                office_id=contract.office_id,
                service_line="driver",
                start_date=start,
                end_date=end,
            )
            db.add(driver)
            await db.flush()
            await queue_renewals(db, now)
            await queue_renewals(db, now)
            await contract_expiry(db, seed["org"], now)
            assert (
                await db.scalar(
                    select(func.count(PolicyNotice.id)).where(
                        PolicyNotice.event == f"driver-contract:{driver.id}:{end}:7"
                    )
                )
                == 1
            )
            assert (
                await db.scalar(
                    select(func.count(PolicyNotice.id)).where(
                        PolicyNotice.event == f"contract-renew:{key}:{end}:7"
                    )
                )
                == 1
            )

    asyncio.run(tick())

    review = {
        "revision": 0,
        "action": "review",
        "end": str(end),
        "note": "Tinjau personel, rekap dan tagihan",
        "reminders": [120, 90, 60, 30, 14, 5],
    }
    assert client.post(url, headers=admin, json=review).status_code == 200
    due = end + timedelta(days=10)
    body = {
        "revision": 1,
        "action": "propose",
        "end": str(end),
        "extend": str(due),
        "document": "DOC-72",
        "note": "Lanjut layanan",
        "settlement_days": 2,
    }
    assert client.post(url, headers=admin, json=body).status_code == 200
    assert client.post(url, headers=admin, json=body).status_code == 409
    decision = {"revision": 2, "action": "approve", "end": str(end), "note": "Sudah diperiksa"}
    assert client.post(url, headers=admin, json=decision).status_code == 403
    assert client.post(url, headers=hr, json=decision).json()["end"] == str(due)

    post = client.post(
        "/api/v1/roster/posts",
        headers=admin,
        json={"office_id": site["id"], "name": "Gate", "code": "G72", "service_line": "security"},
    )
    assert post.status_code == 201, post.text
    for day in [start - timedelta(days=1), due + timedelta(days=1)]:
        at = datetime.combine(day, datetime.min.time(), ZoneInfo("Asia/Jakarta"))
        result = client.post(
            "/api/v1/roster/assignments",
            headers=admin,
            json={
                "office_id": site["id"],
                "post_id": post.json()["id"],
                "employee_id": employee["employee_id"],
                "service_line": "security",
                "duty_date": str(day),
                "planned_start": at.isoformat(),
                "planned_end": (at + timedelta(hours=8)).isoformat(),
            },
        )
        assert result.status_code == 409, result.text
    case = client.post(
        "/api/v1/service-complaints",
        headers=admin,
        json={
            "contract_id": key,
            "incident": "INC72",
            "category": "quality",
            "priority": "high",
            "note": "Internal",
        },
    )
    assert case.status_code == 201, case.text
    for delta in (0, 1, 2, 3):
        monkeypatch.setattr(terms, "today", lambda _, delta=delta: due + timedelta(days=delta))
        response = client.get(root + "settlement", headers=viewer)
        assert response.status_code == 200, response.text
        assert bool(response.json()) == (delta in (1, 2))
        if response.json():
            assert response.json()[0]["cases"][0]["status"] == "open"
            assert "Internal" not in response.text
