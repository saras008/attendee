import asyncio

from sqlalchemy import text

from app.security.rls import apply_rls
from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers, engine


def _office(client, headers, org_id: str, code: str) -> str:
    response = client.post(
        f"/api/v1/offices?organization_id={org_id}",
        headers=headers,
        json={**OFFICE_FIXTURE_PAYLOAD, "name": f"RLS {code}", "code": code},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_reporting_role_cannot_read_cross_tenant_rows(client, seed):
    admin = auth_headers(client)
    office_a = _office(client, admin, str(seed["org"].id), "RLS-A")
    office_b = _office(client, admin, str(seed["other"].id), "RLS-B")

    async def scenario():
        async with engine.begin() as connection:
            await connection.run_sync(apply_rls)

        async with engine.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(text("SET LOCAL ROLE smart_attendance_report"))
            await connection.execute(
                text("SELECT set_config('app.organization_id', :org_id, true)"),
                {"org_id": str(seed["org"].id)},
            )
            visible = set((await connection.execute(text("SELECT id FROM offices"))).scalars().all())
            cross = (
                await connection.execute(
                    text("SELECT id FROM offices WHERE id = :office_id"),
                    {"office_id": office_b},
                )
            ).scalar_one_or_none()
            await transaction.rollback()
            return visible, cross

    visible, cross = asyncio.run(scenario())
    assert str(office_a) in {str(item) for item in visible}
    assert office_b not in visible
    assert cross is None


def test_reporting_role_without_tenant_context_sees_nothing(client, seed):
    admin = auth_headers(client)
    _office(client, admin, str(seed["org"].id), "RLS-C")

    async def scenario():
        async with engine.begin() as connection:
            await connection.run_sync(apply_rls)
        async with engine.connect() as connection:
            transaction = await connection.begin()
            await connection.execute(text("SET LOCAL ROLE smart_attendance_report"))
            rows = (await connection.execute(text("SELECT id FROM offices"))).scalars().all()
            await transaction.rollback()
            return list(rows)

    assert asyncio.run(scenario()) == []
