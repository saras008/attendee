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


def test_worker_reuse_and_revocation(client, seed):
    from importlib import import_module
    import secrets
    from uuid import UUID

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    import pytest
    from sqlalchemy.exc import DBAPIError
    from sqlalchemy.ext.asyncio import create_async_engine

    from app.security.office_reader import read_office_directory
    from tests.conftest import secondary_headers

    admin = auth_headers(client)
    a, b = seed["org"].id, seed["other"].id
    one = UUID(_office(client, admin, str(a), "A1"))
    two = UUID(_office(client, admin, str(a), "A2"))
    three = UUID(_office(client, admin, str(b), "B1"))
    _office(client, admin, str(b), "B2")
    hr = secondary_headers(client, seed, email="hr.reader@example.com", roles=["hr_admin"])
    office = secondary_headers(client, seed, email="office.reader@example.com",
                               roles=["office_admin"], office_id=str(three), organization_id=b)
    def actor(headers):
        return UUID(client.get("/api/v1/auth/permissions", headers=headers).json()["user_id"])

    hr_id, office_id = actor(hr), actor(office)
    migration = import_module("migrations.versions.0092_office_reader")

    def migrate(connection, action):
        with Operations.context(MigrationContext.configure(connection)):
            action()

    async def run():
        login = "office_probe_" + secrets.token_hex(6)
        password = secrets.token_hex(24)
        async with engine.begin() as owner:
            await owner.run_sync(apply_rls)
            await owner.run_sync(migrate, migration.upgrade)
            await owner.exec_driver_sql(
                f"CREATE ROLE {login} LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'"
            )
            await owner.exec_driver_sql(f"GRANT attendance_office_reader TO {login}")
        pool = create_async_engine(engine.url.set(username=login, password=password), pool_size=1, max_overflow=0)

        async def visible(user, org):
            rows = await read_office_directory(pool, actor_id=user, organization_id=org)
            return {row["id"] for row in rows}

        try:
            async with pool.begin() as conn:
                pid = await conn.scalar(text("SELECT pg_backend_pid()"))
                assert await conn.scalar(text("""
                    SELECT NOT rolsuper AND NOT rolbypassrls
                    FROM pg_roles WHERE rolname = session_user
                """))
                assert await conn.scalar(text(
                    "SELECT relowner <> session_user::regrole FROM pg_class WHERE oid='public.offices'::regclass"
                ))
            assert await visible(hr_id, a) == {one, two}
            async with engine.begin() as owner:
                await owner.execute(text("UPDATE offices SET status='inactive' WHERE id=:id"), {"id": two})
            assert await visible(hr_id, a) == {one}
            assert await visible(hr_id, b) == set()
            assert await visible(office_id, b) == {three}
            assert await visible(office_id, a) == set()
            for query in ("SELECT email FROM users", "UPDATE offices SET name='blocked'"):
                with pytest.raises(DBAPIError) as failure:
                    async with pool.begin() as conn:
                        await conn.execute(text("SET LOCAL ROLE attendance_office_reader"))
                        await conn.execute(text("""
                            SELECT set_config('attendance.reader_actor', :actor, true),
                                   set_config('attendance.reader_org', :org, true)
                        """), {"actor": str(hr_id), "org": str(a)})
                        assert (await conn.execute(text("SELECT id FROM offices"))).scalar_one() == one
                        await conn.execute(text(query))
                assert failure.value.orig.sqlstate == "42501"
            async with pool.begin() as conn:
                assert await conn.scalar(text("SELECT pg_backend_pid()")) == pid
                assert await conn.scalar(text("SELECT current_user")) == login
                await conn.execute(text("SET LOCAL ROLE attendance_office_reader"))
                assert (await conn.execute(text("SELECT id FROM offices"))).all() == []
            async with engine.begin() as owner:
                await owner.execute(text("DELETE FROM user_roles WHERE user_id=:uid"), {"uid": hr_id})
            assert await visible(hr_id, a) == set()
            assert await visible(office_id, b) == {three}
        finally:
            await pool.dispose()
            async with engine.begin() as owner:
                await owner.exec_driver_sql(f"DROP ROLE {login}")
                await owner.run_sync(migrate, migration.downgrade)

    asyncio.run(run())


def test_security_waves(seed):
    from datetime import datetime, timezone
    from importlib import import_module
    import secrets
    from uuid import uuid4

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    import pytest
    from sqlalchemy.exc import DBAPIError
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

    from app.models.entities import AuditLog, DeviceNotice, User, UserRole, WebBrowser
    from app.security.security_reader import security_counts

    grants = import_module("migrations.versions.0094_report_grants")
    reader = import_module("migrations.versions.0095_security_reader")
    a, b = seed["org"].id, seed["other"].id
    hr, supervisor, other = uuid4(), uuid4(), uuid4()

    def migrate(conn, action):
        with Operations.context(MigrationContext.configure(conn)):
            action()

    async def run():
        async with AsyncSession(engine) as db:
            for uid, org, role in [(hr, a, "hr_admin"), (supervisor, a, "supervisor"), (other, b, "hr_admin")]:
                db.add(User(id=uid, organization_id=org, email=f"{uid}@example.test",
                            full_name="Synthetic", password_hash="disabled"))
                await db.flush()
                db.add(UserRole(user_id=uid, organization_id=org, role_id=seed["roles"][role].id))
                db.add(WebBrowser(user_id=uid, organization_id=org, browser_hash="private",
                                  last_login=datetime.now(timezone.utc)))
                db.add(DeviceNotice(user_id=uid, organization_id=org, action="lost", event_id=uuid4()))
                for action in ("web.proof_rejected", "unrelated"):
                    db.add(AuditLog(actor_id=uid, organization_id=org, action=action, resource_type="user"))
            db.add(UserRole(user_id=hr, organization_id=a, role_id=seed["roles"]["supervisor"].id))
            await db.commit()
        login = "security_probe_" + secrets.token_hex(6)
        password = secrets.token_hex(24)
        async with engine.begin() as conn:
            await conn.run_sync(apply_rls)
            for table in ("web_browsers", "device_notices"):
                await conn.exec_driver_sql(f"DROP POLICY tenant_isolation ON {table}")
                await conn.exec_driver_sql(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
            await conn.run_sync(migrate, grants.upgrade)
            for table in grants.TABLES:
                assert not await conn.scalar(text(
                    "SELECT has_table_privilege('smart_attendance_report', :table, 'SELECT')"
                ), {"table": table})
            await conn.exec_driver_sql("CREATE TABLE public.probe_default_acl(id int)")
            assert not await conn.scalar(text(
                "SELECT has_table_privilege('smart_attendance_report','public.probe_default_acl','SELECT')"))
            await conn.exec_driver_sql("DROP TABLE public.probe_default_acl")
            await conn.run_sync(migrate, reader.upgrade)
            await conn.exec_driver_sql(
                f"CREATE ROLE {login} LOGIN NOINHERIT NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'")
            await conn.exec_driver_sql(f"GRANT attendance_security_reader TO {login}")
        pool = create_async_engine(engine.url.set(username=login, password=password), pool_size=1, max_overflow=0)

        async def check(actor, org, n):
            assert await security_counts(pool, actor_id=actor, organization_id=org) == dict(
                browsers=n, notices=n, events=n)
        try:
            await check(hr, a, 2)
            await check(hr, b, 0)
            await check(other, b, 1)
            await check(supervisor, a, 1)
            await check(supervisor, b, 0)
            async with pool.begin() as conn:
                await conn.execute(text("SET LOCAL ROLE attendance_security_reader"))
                for table in reader.COLUMNS:
                    assert await conn.scalar(text(f"SELECT count(id) FROM {table}")) == 0
            for query in ("SELECT browser_hash FROM web_browsers", "SELECT after_data FROM audit_logs",
                          "SELECT user_id FROM device_notices", "DELETE FROM device_notices"):
                with pytest.raises(DBAPIError) as error:
                    async with pool.begin() as conn:
                        await conn.execute(text("SET LOCAL ROLE attendance_security_reader"))
                        await conn.execute(text(query))
                assert error.value.orig.sqlstate == "42501"
            async with engine.begin() as conn:
                await conn.execute(text("DELETE FROM user_roles WHERE user_id=:id AND role_id=:role"),
                                   {"id": hr, "role": seed["roles"]["hr_admin"].id})
            await check(hr, a, 1)
            await check(other, b, 1)
        finally:
            await pool.dispose()
            async with engine.begin() as conn:
                await conn.exec_driver_sql(f"DROP ROLE {login}")
                await conn.run_sync(migrate, reader.downgrade)
                await conn.run_sync(migrate, grants.downgrade)
                assert await conn.scalar(text(
                    "SELECT has_table_privilege('smart_attendance_report','web_browsers','SELECT')"))

    asyncio.run(run())
