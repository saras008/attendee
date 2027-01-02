"""Read scope and headcount without issuing separate organization and site queries."""

import asyncio
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession

from app.permissions.context import RoleGrantInfo, TenantContext
from app.phase6.dashboard_summary import _load_office_scope, summary
from tests.conftest import engine
from tests.test_tenant_isolation import _employee, _office


def test_dashboard_summary_query_budget_and_live_scope(client, seed):
    org = seed["org"].id
    office = UUID(_office(client, seed, "SCOPE")["id"])
    _employee(client, seed, "VISIBLE", office_ids=[str(office)])

    async def run():
        async with AsyncSession(engine) as db:
            ctx = TenantContext(user=seed["admin"], roles={"super_admin"})
            conn = (await db.connection()).sync_connection
            queries = []

            def count(*args):
                queries.append(1)

            event.listen(conn, "before_cursor_execute", count)
            try:
                result = await summary(db, ctx, office_id=office, days=7)
                assert result["active_employees"] == 1
                assert result["employment"] == [{"status": "active", "count": 1}]
                assert [row["id"] for row in result["organizations"]] == [seed["other"].id, org]
                assert [row["id"] for row in result["sites"]] == [office]
                assert len(queries) <= 9
                for site, expected in ((office, [org]), (None, [])):
                    reader = TenantContext(
                        user=seed["admin"],
                        roles={"office_admin"},
                        grants=[RoleGrantInfo("office_admin", org, site)],
                    )
                    queries.clear()
                    _, _, _, options = await _load_office_scope(db, reader, None, None)
                    assert [row["id"] for row in options] == expected
                    assert len(queries) == 1
            finally:
                event.remove(conn, "before_cursor_execute", count)

    asyncio.run(run())
