import asyncio
from datetime import UTC, date, datetime, time, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.contracts import WorkWindow
from app.attendance.schemas import AttendanceRecordResponse
from app.attendance.services import attendance_engine
from app.attendance.services.calculator import calculate, work_target_minutes
from app.attendance.services.geofence import validate_geofence
from app.core.exceptions import ConflictError, ValidationError
from app.models.entities import (
    Employee,
    EmployeeOffice,
    EmployeeScheduleAssignment,
    Office,
    Organization,
    WorkSchedule,
    WorkScheduleDay,
)
from app.schedules.services.schedule_service import resolve_work_window
from tests.conftest import engine


@pytest.mark.parametrize(
    ("already_checked_out", "message"),
    [(True, "Check-out has already been recorded"), (False, "No active check-in")],
)
def test_checkout_conflict_distinguishes_completed_workday(monkeypatch, already_checked_out, message):
    now = datetime(2026, 12, 12, 8, 0, tzinfo=UTC)
    employee = SimpleNamespace(id=uuid4())
    ctx = SimpleNamespace(organization_id=uuid4())
    db = SimpleNamespace(scalar=AsyncMock(return_value=employee.id), get=AsyncMock(return_value=SimpleNamespace(timezone="Asia/Jakarta")))
    payload = SimpleNamespace(
        idempotency_key="checkout-test-key", client_event_id=None,
        session_id=uuid4(), session_token="test-session-token",
    )
    monkeypatch.setattr(attendance_engine, "require_self_employee", AsyncMock(return_value=employee))
    monkeypatch.setattr(attendance_engine, "get_submission_event", AsyncMock(return_value=None))
    monkeypatch.setattr(attendance_engine, "_consume_session", AsyncMock())
    monkeypatch.setattr(attendance_engine, "_submission_site", AsyncMock(
        return_value=(SimpleNamespace(timezone="Asia/Jakarta"), SimpleNamespace())
    ))
    monkeypatch.setattr(attendance_engine, "get_open_record", AsyncMock(return_value=None))
    today = AsyncMock(return_value=SimpleNamespace(actual_check_out=now) if already_checked_out else None)
    monkeypatch.setattr(attendance_engine, "get_record_for_workday", today)

    with pytest.raises(ConflictError, match=message):
        asyncio.run(attendance_engine.check_out(db, ctx, payload, None, now=now))

    today.assert_awaited_once_with(db, ctx.organization_id, employee.id, date(2026, 12, 12))


def _window(**overrides) -> WorkWindow:
    values = {
        "organization_id": uuid4(),
        "employee_id": uuid4(),
        "workday": date(2026, 1, 5),
        "timezone": "UTC",
        "schedule_id": uuid4(),
        "shift_id": None,
        "kind": "fixed",
        "is_working_day": True,
        "non_work_reason": None,
        "scheduled_start": datetime(2026, 1, 5, 8, 0, tzinfo=UTC),
        "scheduled_end": datetime(2026, 1, 5, 16, 0, tzinfo=UTC),
        "core_start": None,
        "core_end": None,
        "window_start": None,
        "window_end": None,
        "required_minutes": 480,
        "break_minutes": 30,
        "grace_minutes": 10,
    }
    values.update(overrides)
    return WorkWindow(**values)


def test_calculator_is_deterministic_and_uses_whole_minutes():
    window = _window()
    check_in = datetime(2026, 1, 5, 8, 25, 40, tzinfo=UTC)
    check_out = datetime(2026, 1, 5, 16, 30, 50, tzinfo=UTC)
    breaks = [
        (datetime(2026, 1, 5, 12, 0, tzinfo=UTC),
         datetime(2026, 1, 5, 12, 45, 20, tzinfo=UTC))
    ]
    policy = {"maximum_break_minutes": 60, "overtime_enabled": True, "overtime_minimum_minutes": 30}

    first = calculate(window, check_in=check_in, check_out=check_out, breaks=breaks, policy=policy)
    second = calculate(window, check_in=check_in, check_out=check_out, breaks=breaks, policy=policy)
    assert first == second
    assert first.late_minutes == 15
    assert first.break_minutes == 45
    assert first.actual_work_minutes == 7 * 60 + 20
    assert first.overtime_minutes == 30  # The threshold qualifies the entire interval.
    assert first.attendance_status == "late"
    assert "late_arrival" in first.exception_codes


@pytest.mark.parametrize(
    ("target", "start", "end", "grace", "expected_early", "expected_shortfall"),
    [
        (480, 7, 15, 5, 55, 0),  # Early start met the target despite early departure.
        (540, 8, 16, 5, 0, 60),  # On-schedule departure, below required hours.
        (480, 8, 16, 5, 0, 0),
    ],
)
def test_early_departure_and_work_shortfall_are_independent(
    target, start, end, grace, expected_early, expected_shortfall,
):
    window = _window(required_minutes=target, grace_minutes=grace)
    check_in = datetime(2026, 1, 5, start, tzinfo=UTC)
    check_out = datetime(2026, 1, 5, end, tzinfo=UTC)
    result = calculate(window, check_in=check_in, check_out=check_out)
    record = AttendanceRecordResponse.model_construct(
        actual_check_in=check_in, actual_check_out=check_out, attendance_status="present",
        actual_work_minutes=result.actual_work_minutes,
        target_work_minutes=work_target_minutes(window, None),
    )
    assert result.early_departure_minutes == expected_early
    assert record.work_shortfall_minutes == expected_shortfall
    assert record.model_copy(update={"attendance_status": "rejected"}).work_shortfall_minutes is None
    assert record.model_copy(update={"actual_check_out": None}).work_shortfall_minutes is None
    assert record.model_copy(update={"target_work_minutes": None}).work_shortfall_minutes is None


def test_work_target_for_overnight_shift_uses_scheduled_break():
    start = datetime(2026, 1, 5, 22, tzinfo=UTC)
    end = start + timedelta(hours=9)
    window = _window(
        required_minutes=0, scheduled_start=start, scheduled_end=end,
        break_minutes=60, grace_minutes=5,
    )
    result = calculate(
        window, check_in=start, check_out=end - timedelta(minutes=4),
        breaks=[(start + timedelta(hours=4), start + timedelta(hours=5))],
    )
    assert work_target_minutes(window, None) == 480
    assert result.applied_grace_minutes == 5
    assert result.early_departure_minutes == 0
    assert result.break_minutes == 60
    assert result.actual_work_minutes == 476
    assert work_target_minutes(_window(kind="flexible", required_minutes=540), None) == 540
    assert work_target_minutes(_window(kind="flexible", required_minutes=0), None) is None


def test_calculator_overtime_break_cap_and_flexible_window():
    window = _window(
        kind="flexible",
        core_start=datetime(2026, 1, 5, 9, 0, tzinfo=UTC),
        core_end=datetime(2026, 1, 5, 17, 0, tzinfo=UTC),
        scheduled_end=datetime(2026, 1, 5, 17, 0, tzinfo=UTC),
    )
    check_in = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    check_out = datetime(2026, 1, 5, 19, 15, tzinfo=UTC)
    result = calculate(
        window, check_in=check_in, check_out=check_out,
        breaks=[(datetime(2026, 1, 5, 12, 0, tzinfo=UTC),
                 datetime(2026, 1, 5, 13, 0, tzinfo=UTC))],
        policy={
            "maximum_break_minutes": 30, "overtime_enabled": True,
            "overtime_minimum_minutes": 15, "maximum_daily_work_minutes": 720,
        },
    )
    assert result.break_minutes == 30
    assert result.actual_work_minutes == 9 * 60 + 45
    assert result.overtime_minutes == 105
    assert result.late_minutes == 0
    assert "overtime" in result.exception_codes


def test_outside_geofence_always_requires_approval():
    from app.attendance.contracts import BiometricEvidenceResult
    from app.attendance.services.attendance_engine import _decide
    from app.attendance.services.geofence import GeofenceResult

    status, approval, codes = _decide(
        calculate(
            _window(),
            check_in=datetime(2026, 1, 5, 8, 0, tzinfo=UTC),
            check_out=None,
        ),
        non_work_reason=None,
        geo=GeofenceResult("outside", 5000, 100, 10, uuid4(), None),
        bio=BiometricEvidenceResult("not_required", None, None, "not_required", None),
        values={"require_hr_approval": False, "require_supervisor_approval": False},
    )
    assert status == "pending_review"
    assert approval == "pending"
    assert "outside_geofence" in codes


def test_calculator_non_work_day_does_not_create_late_or_overtime():
    window = _window(is_working_day=False, non_work_reason="rest_day")
    result = calculate(
        window,
        check_in=datetime(2026, 1, 5, 10, 0, tzinfo=UTC),
        check_out=datetime(2026, 1, 5, 18, 0, tzinfo=UTC),
        policy={"overtime_enabled": True},
    )
    assert result.late_minutes == 0
    assert result.overtime_minutes == 0
    assert result.attendance_status == "pending_review"
    assert "rest_day" in result.exception_codes


def test_schedule_resolver_fixed_overnight_and_flexible(seed):
    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            org = await db.get(Organization, seed["org"].id)
            employee = Employee(
                organization_id=org.id, employee_number="SCHED-1", full_name="Schedule User",
                email="sched1@example.com",
            )
            db.add(employee)
            await db.flush()
            today = datetime.now(UTC).date()
            fixed = WorkSchedule(
                organization_id=org.id, name="Night Shift", code="NIGHT",
                schedule_type="fixed", timezone="UTC", effective_from=today - timedelta(days=1),
                effective_until=today + timedelta(days=30), required_minutes=480,
            )
            db.add(fixed)
            await db.flush()
            db.add(WorkScheduleDay(
                organization_id=org.id, schedule_id=fixed.id, weekday=today.weekday(),
                is_working_day=True, start_time=time(22, 0), end_time=time(6, 0),
                break_duration_minutes=30, grace_period_minutes=5,
            ))
            db.add(EmployeeScheduleAssignment(
                organization_id=org.id, employee_id=employee.id, schedule_id=fixed.id,
                effective_from=today - timedelta(days=1), effective_until=today + timedelta(days=30),
            ))
            await db.commit()

            fixed_window = await resolve_work_window(
                db, employee, today, datetime.now(UTC)
            )
            assert fixed_window.kind == "fixed"
            assert fixed_window.is_working_day is True
            assert fixed_window.scheduled_start == datetime.combine(
                today, time(22, 0), tzinfo=UTC
            )
            assert fixed_window.scheduled_end == datetime.combine(
                today + timedelta(days=1), time(6, 0), tzinfo=UTC
            )
            assert fixed_window.grace_minutes == 5
            assert fixed_window.break_minutes == 30

            flexible = WorkSchedule(
                organization_id=org.id, name="Flexible", code="FLEX",
                schedule_type="flexible", timezone="UTC", effective_from=today - timedelta(days=1),
                effective_until=today + timedelta(days=30), required_minutes=480,
                core_start_time=time(9, 0), core_end_time=time(17, 0),
                window_start_time=time(7, 0), window_end_time=time(19, 0),
            )
            db.add(flexible)
            await db.flush()
            assignment = await db.scalar(
                select(EmployeeScheduleAssignment).where(
                    EmployeeScheduleAssignment.employee_id == employee.id
                )
            )
            assignment.schedule_id = flexible.id
            assignment.effective_from = today - timedelta(days=1)
            assignment.effective_until = today + timedelta(days=30)
            await db.commit()

            flex_window = await resolve_work_window(
                db, employee, today, datetime.now(UTC)
            )
            assert flex_window.kind == "flexible"
            assert flex_window.core_start == datetime.combine(
                today, time(9, 0), tzinfo=UTC
            )
            assert flex_window.scheduled_end == datetime.combine(
                today, time(17, 0), tzinfo=UTC
            )

    asyncio.run(scenario())


def test_geofence_uses_postgis_distance_and_accuracy(seed):
    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            org = await db.get(Organization, seed["org"].id)
            office = Office(
                organization_id=org.id, name="HQ", code="HQ", latitude=0.0, longitude=0.0,
                geofence_radius=100, geofence_override_enabled=False, timezone="UTC",
                status="active",
            )
            db.add(office)
            await db.flush()
            employee = Employee(
                organization_id=org.id, employee_number="GEO-1", full_name="Geo User",
                email="geo1@example.com",
            )
            db.add(employee)
            await db.flush()
            db.add(EmployeeOffice(
                employee_id=employee.id, office_id=office.id, organization_id=org.id,
                is_primary=True,
            ))
            await db.commit()

            now = datetime.now(UTC)
            policy = {
                "geofence_radius_meters": 100,
                "max_gps_accuracy_meters": 50,
                "max_clock_skew_seconds": 300,
            }
            inside = await validate_geofence(
                db, organization_id=org.id, office_id=office.id,
                latitude=0.0001, longitude=0.0001, gps_accuracy_meters=10,
                policy=policy, device_timestamp=now, server_timestamp=now,
            )
            # One degree of longitude at the equator spans 111319.49 metres.
            for metres, expected in ((99.99, "inside"), (100.01, "outside")):
                edge = await validate_geofence(
                    db, organization_id=org.id, office_id=office.id,
                    latitude=0, longitude=metres / 111319.490793, gps_accuracy_meters=50,
                    policy=policy, device_timestamp=now, server_timestamp=now,
                )
                assert edge.status == expected
            assert inside.status == "inside"
            assert inside.distance_meters is not None and inside.distance_meters < 100

            outside = await validate_geofence(
                db, organization_id=org.id, office_id=office.id,
                latitude=0.02, longitude=0.02, gps_accuracy_meters=10,
                policy=policy, device_timestamp=now, server_timestamp=now,
            )
            assert outside.status == "outside"
            assert outside.distance_meters > 100

            poor = await validate_geofence(
                db, organization_id=org.id, office_id=office.id,
                latitude=0.0, longitude=0.0, gps_accuracy_meters=75,
                policy=policy, device_timestamp=now, server_timestamp=now,
            )
            assert poor.status == "poor_accuracy"

            skew = await validate_geofence(
                db, organization_id=org.id, office_id=office.id,
                latitude=0.0, longitude=0.0, gps_accuracy_meters=10,
                policy=policy, device_timestamp=now + timedelta(minutes=10),
                server_timestamp=now,
            )
            assert skew.status == "manual_review"
            assert skew.reason == "device_clock_inconsistency"

            with pytest.raises(ValidationError) as error:
                await validate_geofence(
                    db, organization_id=seed["other"].id, office_id=office.id,
                    latitude=0.0, longitude=0.0, gps_accuracy_meters=10,
                    policy=policy, device_timestamp=now, server_timestamp=now,
                )
            assert error.value.code == "unauthorized_office"

    asyncio.run(scenario())


def test_overnight_checkout_deadline_is_inclusive(monkeypatch):
    end = datetime(2026, 12, 29, 23, tzinfo=UTC)
    active = SimpleNamespace(
        attendance_date=date(2026, 12, 29), scheduled_check_out=end,
        policy_snapshot={"allowed_late_checkout_minutes": 30}, roster_assignment_id=uuid4(),
    )
    monkeypatch.setattr(attendance_engine, "get_open_record", AsyncMock(return_value=active))
    ctx = SimpleNamespace(organization_id=uuid4())
    deadline = end + timedelta(minutes=30)

    async def check(at, day, duty=None):
        await attendance_engine.require_available_shift(None, ctx, uuid4(), day, duty, at)

    tomorrow = date(2026, 12, 30)
    with pytest.raises(ConflictError):
        asyncio.run(check(deadline, tomorrow))
    after = deadline + timedelta(seconds=1)
    asyncio.run(check(after, tomorrow))
    with pytest.raises(ConflictError):
        asyncio.run(check(after, active.attendance_date, SimpleNamespace(id=active.roster_assignment_id)))
    asyncio.run(check(after, active.attendance_date, SimpleNamespace(id=uuid4())))
    active.policy_snapshot = {"work_window": {"kind": "flexible", "window_end": end.isoformat()}}
    assert attendance_engine.checkout_deadline(active) == end


def test_submission_site_single_scoped_read(seed, employee):
    async def verify():
        calls = []

        def count(*args):
            calls.append(1)

        async with AsyncSession(engine) as db:
            office_id = UUID(employee["office_id"])
            org_id = seed["org"].id
            connection = (await db.connection()).sync_connection
            event.listen(connection, "before_cursor_execute", count)
            try:
                org, office = await attendance_engine._submission_site(db, org_id, office_id)
                assert await db.get(Office, office_id) is office
                assert await db.get(Organization, org_id) is org
                assert len(calls) == 1
                with pytest.raises(ConflictError):
                    await attendance_engine._submission_site(db, seed["other"].id, office_id)
            finally:
                event.remove(connection, "before_cursor_execute", count)

    asyncio.run(verify())
