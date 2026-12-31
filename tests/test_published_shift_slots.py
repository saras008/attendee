"""Published slots stay visible while replacements are being drafted."""

import asyncio
from datetime import UTC, date, datetime, time
from importlib import import_module
from uuid import UUID

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import EmployeeDailyShift, Shift, ShiftScheduleWeek
from app.phase6.summary_roster import _published_daily_shifts
from app.schedules.services.shift_service import reference_summary
from tests.conftest import engine
from tests.test_shift_matrix_api import WEEK_START, _create_shift


def test_migration_preserves_legacy_off_and_refuses_lossy_downgrade(seed):
    migration = import_module("migrations.versions.0110_daily_shifts")

    def drill(conn):
        sql = conn.exec_driver_sql
        sql("CREATE SCHEMA slots_drill")
        sql("SET LOCAL search_path TO slots_drill")
        sql("CREATE TABLE employee_daily_shifts (shift_id uuid)")
        sql("INSERT INTO employee_daily_shifts VALUES (NULL),(gen_random_uuid())")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert sql(
                "SELECT additional_shift_ids FROM employee_daily_shifts"
            ).scalars().all() == [[], []]
            migration.downgrade()
            migration.upgrade()
            sql(
                "UPDATE employee_daily_shifts SET additional_shift_ids=jsonb_build_array(gen_random_uuid()) WHERE shift_id IS NOT NULL"
            )
            with pytest.raises(DBAPIError, match="Retain published duties"), conn.begin_nested():
                migration.downgrade()
            assert (
                sql(
                    "SELECT max(jsonb_array_length(additional_shift_ids)) FROM employee_daily_shifts"
                ).scalar()
                == 1
            )

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(drill)
            await conn.rollback()

    asyncio.run(run())


def test_extra_published_shift_visible_and_template_locked(client, seed, employee, monkeypatch):
    site = employee["office_id"]
    person = UUID(employee["employee_id"])
    org = seed["org"].id
    day = date.fromisoformat(WEEK_START)
    ids = [
        _create_shift(seed, site, name=code, code=code, start=time(h), end=time(h + 3))
        for h, code in [(7, "AM"), (13, "PM"), (17, "REVISED")]
    ]

    async def setup():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                ShiftScheduleWeek(
                    organization_id=org,
                    office_id=UUID(site),
                    week_start=day,
                    status="published",
                    published_at=datetime.now(UTC),
                    draft_cells={str(person): {WEEK_START: [ids[0], ids[2]]}},
                )
            )
            db.add(
                EmployeeDailyShift(
                    employee_id=person,
                    organization_id=org,
                    work_date=day,
                    shift_id=UUID(ids[0]),
                    additional_shift_ids=[ids[1]],
                )
            )
            await db.flush()
            for key in ids[1:]:
                summary = await reference_summary(db, await db.get(Shift, UUID(key)))
                assert {"type": "schedule", "count": 1} in summary
            shifts = await _published_daily_shifts(
                db, [person], {UUID(site)}, day, day, set(), datetime.now(UTC), []
            )
            assert {str(row[6]) for row in shifts} == set(ids[:2])

    asyncio.run(setup())
    result = client.get(
        "/api/v1/employees/me/shift/current",
        headers=employee["headers"],
        params={"on_date": WEEK_START},
    )
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["shift_id"] == ids[0]
    assert [s["shift_id"] for s in data["additional_shifts"]] == [ids[1]]
    assert "REVISED" not in result.text

    from app.models.entities import Office
    from app.self_service import service

    async def move_clock():
        async with AsyncSession(engine) as db, db.begin():
            (await db.get(Office, UUID(site))).timezone = "Asia/Jayapura"

    asyncio.run(move_clock())
    monkeypatch.setattr(service, "utcnow", lambda: datetime(2037, 5, 31, 16, tzinfo=UTC))
    current = client.get("/api/v1/employees/me/shift/current", headers=employee["headers"])
    assert current.json() == data


def test_rotation_calendar_and_publication_share_site_rules(client, seed, employee):
    from tests.conftest import auth_headers

    root = "/api/v1/shift-matrix"
    admin = auth_headers(client)
    person, site = employee["employee_id"], employee["office_id"]
    early, late = [
        _create_shift(seed, site, name=code, code=code, start=time(h), end=time(h + 5))
        for h, code in [(7, "FIRST"), (15, "SECOND")]
    ]
    week = {"office_id": site, "week_start": WEEK_START}
    plan = {
        **week,
        "employee_ids": [person],
        "cycle": [early, None],
        "cycle_start": WEEK_START,
        "expected_updated_at": None,
        "preview": True,
    }
    preview = client.post(root + "/rotation", headers=admin, json=plan)
    assert preview.status_code == 200, preview.text
    data = preview.json()

    def apply():
        return client.post(
            root + "/rotation",
            headers=admin,
            json={
                **plan,
                "preview": False,
                "preview_hash": data["preview_hash"],
                "expected_filled": data["filled"],
            },
        )

    stored = apply()
    assert stored.status_code == 200, stored.text
    assert apply().status_code == 409
    version = stored.json()["updated_at"]

    def edit():
        return client.post(
            root + "/batch",
            headers=admin,
            json={
                "office_id": site,
                "weeks": [{"week_start": WEEK_START, "expected_updated_at": version}],
                "cells": [
                    {"employee_id": person, "work_date": WEEK_START, "shift_ids": [early, late]}
                ],
                "preview": False,
            },
        )

    def cap(limit):
        result = client.put(
            root + "/policy/" + site, headers=admin, json={"max_daily_minutes": limit}
        )
        assert result.status_code == 200, result.text

    cap(599)
    assert edit().status_code == 422
    cap(600)
    changed = edit()
    assert changed.status_code == 200, changed.text

    def publish():
        return client.post(
            root + "/publish",
            headers=admin,
            json={**week, "expected_updated_at": changed.json()["weeks"][0]["updated_at"]},
        )

    def mobile():
        return client.get(
            "/api/v1/employees/me/shift/current",
            headers=employee["headers"],
            params={"on_date": WEEK_START},
        )

    cap(599)
    assert publish().status_code == 422
    assert mobile().status_code == 404
    cap(600)
    result = publish()
    assert result.status_code == 200, result.text
    assert mobile().json()["additional_shifts"][0]["shift_id"] == late
