"""Exercise the production DDL against a synthetic legacy approval."""

import asyncio
from importlib import import_module

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import DBAPIError

from tests.conftest import engine


def test_preserve_approved_vacancies(seed):
    migration = import_module("migrations.versions.0112_shortages")

    def drill(conn):
        sql = conn.exec_driver_sql
        sql("CREATE SCHEMA shortage_drill")
        sql("SET LOCAL search_path TO shortage_drill")
        sql("CREATE TABLE shift_exception_requests (status text)")
        sql("INSERT INTO shift_exception_requests VALUES ('approved')")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert sql("SELECT * FROM shift_exception_requests").one() == ("approved", None, [])
            migration.downgrade()
            migration.upgrade()
            sql("""UPDATE shift_exception_requests SET shortages='[{"shortage":2}]'""")
            with pytest.raises(DBAPIError, match="Retain shortage decisions"), conn.begin_nested():
                migration.downgrade()
            assert sql("SELECT shortages FROM shift_exception_requests").scalar() == [
                {"shortage": 2}
            ]

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())


def test_workflow_migrations_match_models(seed):
    from sqlalchemy import inspect

    from app.models import BkoRequest, ShiftResponse, ShiftSwap

    def drill(conn):
        sql = conn.exec_driver_sql
        sql("CREATE SCHEMA workflow_drill")
        sql("SET LOCAL search_path TO workflow_drill, public")
        with Operations.context(MigrationContext.configure(conn)):
            for version, model in [
                ("0111_shift_responses", ShiftResponse),
                ("0114_bko_requests", BkoRequest),
                ("0115_shift_swaps", ShiftSwap),
            ]:
                migration = import_module("migrations.versions." + version)
                migration.upgrade()
                columns = inspect(conn).get_columns(model.__tablename__, schema="workflow_drill")
                assert {col["name"]: col["nullable"] for col in columns} == {
                    c.name: c.nullable for c in model.__table__.columns
                }
                migration.downgrade()
                assert not inspect(conn).has_table(model.__tablename__, schema="workflow_drill")

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())


def test_legacy_overtime_has_no_fabricated_review(seed):
    migration = import_module("migrations.versions.0116_overtime_snapshot")

    def drill(conn):
        sql = conn.exec_driver_sql
        sql("CREATE SCHEMA overtime_drill")
        sql("SET LOCAL search_path TO overtime_drill")
        sql("CREATE TABLE report_overtime_requests (approved_minutes integer)")
        sql("INSERT INTO report_overtime_requests VALUES (45)")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert sql("SELECT * FROM report_overtime_requests").one() == (45, None)
            migration.downgrade()
            migration.upgrade()
            sql("""UPDATE report_overtime_requests SET work_snapshot='{"minutes":45}'""")
            with pytest.raises(DBAPIError, match="Preserve overtime"), conn.begin_nested():
                migration.downgrade()

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())
