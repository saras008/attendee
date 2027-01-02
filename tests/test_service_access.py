import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import ClientServiceContract, Employee
from tests.conftest import auth_headers, engine
from tests.test_leave_api import _employee_with_account
from tests.test_phase6_api import _create_office


def test_scoped_service_dashboard(client, seed):
    admin = auth_headers(client)
    site = _create_office(client, admin, seed["org"].id)["id"]
    supervisor = _employee_with_account(
        client, seed, number="CLEAN-SCOPE", roles=["supervisor"], office_id=site
    )
    headers = supervisor["headers"]
    today = datetime.now(UTC).date()

    async def change(statement):
        async with AsyncSession(engine) as db:
            await db.execute(statement)
            await db.commit()

    asyncio.run(
        change(
            update(Employee)
            .where(Employee.id == UUID(supervisor["id"]))
            .values(service_line="cleaning")
        )
    )
    result = client.post(
        "/api/v1/client-portal/admin/customers",
        headers=admin,
        json={
            "name": "Services test",
            "code": "TEST-SVC",
            "user_ids": [],
            "contracts": [
                {
                    "office_id": site,
                    "service_line": s,
                    "start_date": (today - timedelta(days=4)).isoformat(),
                }
                for s in ("security", "cleaning")
            ],
        },
    )
    assert result.status_code == 201, result.text
    path = "/api/v1/admin/dashboard/"

    def get(route, **kwargs):
        return client.get(path + route, headers=headers, params={"office_id": site, **kwargs})

    rows = get("services").json()
    assert [r["service_line"] for r in rows] == ["cleaning"]
    assert rows[0]["coverage"] is None
    for endpoint in ("services", "summary", "cases"):
        assert get(endpoint, service_line="security").status_code == 403
    assert get("summary", sections="live").status_code == 200
    grants = client.get("/api/v1/auth/permissions", headers=headers).json()["permissions"]
    assert grants["dashboard.cleaning"] and not grants["dashboard.security"]
    asyncio.run(
        change(
            update(ClientServiceContract)
            .where(
                ClientServiceContract.office_id == UUID(site),
                ClientServiceContract.service_line == "cleaning",
            )
            .values(end_date=today - timedelta(days=2))
        )
    )
    assert get("services").json() == []
