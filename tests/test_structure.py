import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee
from tests.conftest import engine, secondary_headers


def test_manager_cycle_and_position_do_not_grant_access(client, seed):
    hr = secondary_headers(client, seed, email="personnel@primary.example.com", roles=["hr_admin"])
    for name in ("surya", "wijaya", "melati"):
        secondary_headers(client, seed, email=name + "@primary.example.com", roles=["supervisor"])

    async def people():
        async with AsyncSession(engine) as db:
            return dict((await db.execute(select(Employee.full_name, Employee.id))).all())

    people_by_name = asyncio.run(people())
    a, b, c = [str(people_by_name[i]) for i in ("surya", "wijaya", "melati")]
    prefix = "/api/v1/employees/"

    def change(uid, manager, **extra):
        return client.patch(prefix + uid, headers=hr, json={"manager_id": manager, **extra})

    position = client.post(
        "/api/v1/positions?organization_id=" + str(seed["org"].id),
        headers=hr,
        json={"name": "Direktur", "code": "DIR"},
    ).json()["id"]
    before = client.get(prefix + a + "/account", headers=hr).json()["roles"]
    assert change(a, b, position_id=position).status_code == 200
    assert client.get(prefix + a + "/account", headers=hr).json()["roles"] == before
    assert change(b, a, position_id=position).status_code == 422
    unchanged = client.get(prefix + b, headers=hr).json()
    assert unchanged["manager_id"] is None and unchanged["position_id"] is None
    assert change(b, c).status_code == 200
    assert change(c, a).status_code == 422
    assert change(a, None).status_code == 200
    assert change(c, a).status_code == 200


def test_temporary_manager_boundaries(client, seed, employee):
    from datetime import datetime, timedelta
    from uuid import UUID
    from zoneinfo import ZoneInfo

    from sqlalchemy import update

    from app.models.entities import utcnow

    hr = secondary_headers(client, seed, email="pengelola@primary.example.com", roles=["hr_admin"])
    lead = secondary_headers(client, seed, email="atasan@primary.example.com", roles=["supervisor"])
    acting = secondary_headers(
        client, seed, email="wakil@primary.example.com", roles=["supervisor"]
    )

    async def managers():
        async with AsyncSession(engine) as db:
            return dict((await db.execute(select(Employee.full_name, Employee.id))).all())

    ids = asyncio.run(managers())
    prefix = "/api/v1/employees/"
    base = prefix + employee["employee_id"]
    url = base + "/employment/acting-manager"
    assert (
        client.patch(base, json={"manager_id": str(ids["atasan"])}, headers=hr).status_code == 200
    )
    planned = {"start": "2031-03-31", "end": "2031-04-01", "manager_id": str(ids["wakil"])}
    assert client.post(url, json=planned, headers=hr).status_code == 200
    assert client.get(base + "/employment", headers=hr).json()["acting"]["end"] == "2031-04-01"
    assert client.delete(url + "/" + str(ids["wakil"]), headers=hr).status_code == 200
    day = datetime.now(ZoneInfo("Asia/Jakarta")).date().isoformat()
    body = {"start": day, "end": day, "manager_id": str(ids["wakil"])}
    assert client.post(url, json=body, headers=lead).status_code == 403
    assert client.post(url, json=body, headers=hr).status_code == 200
    assert client.post(url, json=body, headers=hr).status_code == 409

    def visible(headers):
        return any(
            row["id"] == employee["employee_id"]
            for row in client.get("/api/v1/employees", headers=headers).json()["items"]
        )

    assert visible(acting) and not visible(lead)

    async def expire():
        async with AsyncSession(engine) as db, db.begin():
            await db.execute(
                update(Employee)
                .where(Employee.id == UUID(employee["employee_id"]))
                .values(
                    acting_from=utcnow() - timedelta(days=1),
                    acting_until=utcnow() - timedelta(seconds=1),
                )
            )

    asyncio.run(expire())
    assert visible(lead) and not visible(acting)
    assert client.get(base + "/employment", headers=hr).json()["acting"] is None


def test_site_supervisor_cannot_take_another_sites_team(client, seed, employee):
    from tests.test_auth_placement import _office

    site = _office(client, seed, "Unit Selatan", "SEL")
    hr = secondary_headers(client, seed, email="ops-hr@primary.example.com", roles=["hr_admin"])
    secondary_headers(
        client, seed, email="fieldlead@primary.example.com", roles=["squad_leader"], office_id=site
    )

    async def lead_id():
        async with AsyncSession(engine) as db:
            return str(
                await db.scalar(
                    select(Employee.id).where(Employee.email == "fieldlead@primary.example.com")
                )
            )

    manager = asyncio.run(lead_id())
    base = "/api/v1/employees/" + employee["employee_id"]
    assert client.patch(base, headers=hr, json={"manager_id": manager}).status_code == 422
    body = {"manager_id": manager, "start": "2031-03-31", "end": "2031-04-01"}
    assert (
        client.post(base + "/employment/acting-manager", headers=hr, json=body).status_code == 422
    )
    assert client.get(base, headers=hr).json()["manager_id"] is None
