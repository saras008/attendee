"""ADR 0015 keeps shift eligibility, actuals and payable minutes distinct."""

import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.calculator import calculate
from app.models.entities import AttendanceRecord, ReportOvertimeRequest
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_attendance_units import _window
from tests.test_reports_api import _create_employee, _create_office, _seed_attendance


def test_location_threshold_qualifies_whole_interval():
    w = _window()
    for minimum, expected in [(30, 45), (60, 0)]:
        result = calculate(
            w,
            check_in=w.scheduled_start,
            check_out=w.scheduled_end + timedelta(minutes=45),
            prior_work_minutes=120,
            policy={"overtime_enabled": True, "overtime_minimum_minutes": minimum},
        )
        assert result.actual_work_minutes == 525
        assert result.overtime_minutes == expected


def test_hours_are_rechecked_before_approval_and_payroll(client, seed):
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="overtime-reviewer@example.com", roles=["hr_admin"])
    org = seed["org"].id
    site = _create_office(client, admin, org)["id"]
    other = _create_office(client, admin, org)["id"]
    employee = _create_employee(client, admin, org, [site, other])["id"]
    start = datetime(2025, 6, 1, 15, tzinfo=UTC)
    _seed_attendance(org, employee, site, start.date())

    async def set_duty(office, first):
        async with AsyncSession(engine) as db, db.begin():
            row = await db.scalar(
                select(AttendanceRecord).where(AttendanceRecord.office_id == office)
            )
            row.scheduled_check_in = row.actual_check_in = first
            row.scheduled_check_out = first + timedelta(hours=8)
            row.actual_check_out = row.scheduled_check_out + timedelta(minutes=45)
            row.target_work_minutes = 480
            row.actual_work_minutes = 525
            row.overtime_minutes = 45 if office == site else 0
            return row.id

    key = asyncio.run(set_duty(site, start))

    def entry():
        response = client.get(
            "/api/v1/reports/attendance",
            headers=admin,
            params={
                "include_detail": True,
                "office_id": site,
                "date_from": start.date().isoformat(),
                "date_to": start.date().isoformat(),
            },
        )
        assert response.status_code == 200, response.text
        return next(r for r in response.json()["detail"]["entries"] if r["record_id"] == str(key))

    def act(action, minutes, code=200):
        r = client.post(
            f"/api/v1/reports/overtime/{key}",
            headers=admin if action == "request" else hr,
            json={"action": action, "minutes": minutes},
        )
        assert r.status_code == code, r.text

    initial = entry()
    assert [
        initial[k]
        for k in ("planned", "actual", "regular", "extra", "overtime", "unapproved", "payroll")
    ] == [480, 525, 480, 45, 45, 45, None]
    assert initial["can_request"]
    act("request", 45)
    assert entry()["requested_by_me"] and entry()["payroll"] is None
    asyncio.run(set_duty(site, start + timedelta(minutes=1)))
    act("approve", 40, 409)
    assert entry()["stale_decision"] and entry()["can_request"]
    act("request", 45)
    act("approve", 40)
    assert entry()["payroll"] == 40 and entry()["unapproved"] == 5
    asyncio.run(set_duty(site, start))
    assert entry()["stale_decision"] and entry()["payroll"] is None
    act("request", 45)
    act("approve", 45)
    _seed_attendance(org, employee, other, start.date() + timedelta(days=1))
    asyncio.run(set_duty(other, start + timedelta(hours=8)))
    blocked = entry()
    assert blocked["overlap"] and blocked["payroll"] is None and not blocked["can_request"]
    act("request", 45, 409)
    asyncio.run(set_duty(other, start + timedelta(hours=8, minutes=45)))
    assert not entry()["overlap"] and entry()["payroll"] == 45

    async def legacy():
        async with AsyncSession(engine) as db, db.begin():
            decision = await db.get(ReportOvertimeRequest, key)
            decision.work_snapshot = None

    asyncio.run(legacy())
    assert entry()["payroll"] is None and entry()["stale_decision"]
