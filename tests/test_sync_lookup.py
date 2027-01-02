"""Exercise the consolidated lookup and revalidation against disposable PostgreSQL."""

import asyncio
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event as sql_event
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.repositories import get_submission_event
from app.attendance.services.calendar import non_work_reason
from app.biometrics.services._common import require_self_employee
from app.core.exceptions import ValidationError
from app.models.entities import AttendanceEvent, CompanyHoliday, Employee, LeaveAbsence
from tests.conftest import engine


def test_scoped_lookup_and_locked_employee_refresh(seed, employee):
    async def exercise():
        org = seed["org"].id
        person = UUID(employee["employee_id"])
        now = datetime.now(UTC)
        async with AsyncSession(engine) as db:

            def event(client, key):
                return AttendanceEvent(
                    organization_id=org,
                    employee_id=person,
                    event_type="check_in",
                    event_timestamp=now,
                    server_received_at=now,
                    geofence_status="inside",
                    client_event_id=client,
                    idempotency_key=key,
                )

            older = event(None, "legacy-key")
            primary = event("primary-client", "primary-key")
            db.add_all([older, primary])
            await db.flush()
            assert (
                await get_submission_event(
                    db, org, person, "primary-client", "legacy-key", client_first=True
                )
                is primary
            )
            assert (
                await get_submission_event(
                    db, org, person, "other-client", "legacy-key", client_first=True
                )
                is older
            )
            assert (
                await get_submission_event(
                    db, org, uuid4(), "primary-client", "legacy-key", client_first=True
                )
                is None
            )
            assert (
                await get_submission_event(
                    db, uuid4(), person, "primary-client", "legacy-key", client_first=True
                )
                is None
            )

            assert (
                await get_submission_event(
                    db, org, person, "primary-client", "legacy-key", client_first=False
                )
                is older
            )
            assert (
                await get_submission_event(
                    db, org, person, "primary-client", "unknown", client_first=False
                )
                is primary
            )
            assert (
                await get_submission_event(db, org, person, None, "unknown", client_first=False)
                is None
            )

            def assert_scope(actual):
                assert actual == org

            ctx = SimpleNamespace(employee_id=person, assert_org_access=assert_scope)
            cached = await require_self_employee(db, ctx)
            await db.execute(
                update(Employee)
                .where(Employee.id == person)
                .values(employment_status="terminated")
                .execution_options(synchronize_session=False)
            )
            assert cached.employment_status == "active"
            with pytest.raises(ValidationError, match="Employee is not active"):
                await require_self_employee(db, ctx, for_update=True)

    asyncio.run(exercise())


def test_calendar_one_statement_preserves_scope_dates_and_precedence(seed, employee):
    async def exercise():
        org, other = seed["org"].id, seed["other"].id
        person = UUID(employee["employee_id"])
        day = date(2026, 10, 10)
        tomorrow = day + timedelta(days=1)
        async with AsyncSession(engine) as db:
            holiday = CompanyHoliday(organization_id=org, holiday_date=day, name="Local")
            leave = LeaveAbsence(
                organization_id=org, employee_id=person, start_date=day, end_date=tomorrow
            )
            db.add_all(
                [
                    holiday,
                    leave,
                    CompanyHoliday(organization_id=other, holiday_date=tomorrow, name="Other"),
                ]
            )
            await db.flush()
            statements = 0
            connection = await db.connection()

            @sql_event.listens_for(connection.sync_connection, "before_cursor_execute")
            def count(*_):
                nonlocal statements
                statements += 1

            async def reason(on_date=day, tenant=org, worker=person):
                await db.flush()
                before = statements
                value = await non_work_reason(
                    db, organization_id=tenant, employee_id=worker, workday=on_date
                )
                assert statements - before == 1
                return value

            assert await reason() == "holiday"
            assert await reason(tenant=other) is None
            assert await reason(tomorrow) == "approved_leave"
            assert await reason(tomorrow, worker=uuid4()) is None
            holiday.status = "inactive"
            assert await reason() == "approved_leave"
            assert await reason(day - timedelta(days=1)) is None
            assert await reason(tomorrow + timedelta(days=1)) is None
            leave.status = "cancelled"
            assert await reason() is None

    asyncio.run(exercise())


def test_effective_policy_single_lookup_prefers_site_and_rejects_other_tenants(seed, employee):
    from app.attendance.services.policy import resolve_policy
    from app.models.entities import AttendancePolicy

    async def exercise():
        org = seed["org"].id
        other = seed["other"].id
        site = UUID(employee["office_id"])
        day = date(2026, 10, 10)
        now = datetime(2026, 10, 10, 12, tzinfo=UTC)
        async with AsyncSession(engine) as db:
            connection = await db.connection()
            statements = 0

            @sql_event.listens_for(connection.sync_connection, "before_cursor_execute")
            def count(*_):
                nonlocal statements
                statements += 1

            async def read(office=site, on_date=day, organization=org):
                await db.flush()
                before = statements
                result = await resolve_policy(
                    db, organization_id=organization, office_id=office, on_date=on_date, now=now
                )
                assert statements - before == 1
                return result

            default = await read()
            assert default.office_id is None
            with pytest.raises(ValidationError, match="No active attendance policy"):
                await read(organization=other)

            def add(code, office, start, created=now):
                policy = AttendancePolicy(
                    organization_id=org,
                    office_id=office,
                    name=code,
                    code=code,
                    effective_from=start,
                    effective_until=day + timedelta(days=1),
                    created_at=created,
                )
                db.add(policy)
                return policy

            previous = add("previous", site, day - timedelta(days=2))
            first = add("first", site, day - timedelta(days=1), now - timedelta(seconds=1))
            latest = add("latest", site, day - timedelta(days=1))
            newer_org = add("org", None, day)
            assert await read() is latest
            assert await read(office=uuid4()) is newer_org
            assert await read(office=None) is newer_org
            assert await read(on_date=day + timedelta(days=1)) is default
            latest.status = "inactive"
            assert await read() is first
            first.status = "archived"
            assert await read() is previous

    asyncio.run(exercise())
