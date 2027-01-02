import asyncio
from datetime import datetime, time, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AttendanceRecord,
    Employee,
    EmployeeDailyShift,
    EmployeeOffice,
    EmployeeScheduleAssignment,
    EmploymentExit,
    PlacementChange,
    Shift,
    ShiftScheduleWeek,
    WorkSchedule,
    WorkScheduleDay,
)
from tests.conftest import auth_headers, engine
from tests.test_reports_api import JAKARTA, _create_employee, _create_office, _seed_attendance


def test_fixed_schedule_uses_workday_site_and_exit(client, seed):
    admin, org = auth_headers(client), seed["org"].id
    old, new = [UUID(_create_office(client, admin, org)["id"]) for _ in range(2)]
    person = UUID(_create_employee(client, admin, org, [str(old)])["id"])
    start = datetime.now(JAKARTA).date() - timedelta(days=10)
    start -= timedelta(days=start.weekday())
    end = start + timedelta(days=4)
    _seed_attendance(org, person, old, start, "present")

    async def transfer():
        async with AsyncSession(engine) as db:
            record = await db.scalar(
                select(AttendanceRecord).where(AttendanceRecord.employee_id == person)
            )
            record.actual_check_in = datetime.combine(start, time(8), JAKARTA)
            employee = await db.get(Employee, person)
            initial = await db.scalar(
                select(PlacementChange).where(PlacementChange.employee_id == person)
            )
            initial.effective_at = datetime.combine(start, time.min, JAKARTA)
            await db.delete(await db.get(EmployeeOffice, (person, old)))
            await db.flush()
            employee.employment_status = "terminated"
            db.add(
                EmployeeOffice(
                    organization_id=org, employee_id=person, office_id=new, is_primary=True
                )
            )
            db.add(
                PlacementChange(
                    organization_id=org,
                    employee_id=person,
                    state="applied",
                    kind="transfer",
                    effective_at=datetime.combine(start + timedelta(days=3), time.min, JAKARTA),
                    locations=[{"id": str(new), "primary": True}],
                    impact={"from": {"id": str(old)}},
                )
            )
            db.add(
                EmploymentExit(
                    organization_id=org,
                    employee_id=person,
                    actor_id=seed["admin"].id,
                    effective_at=datetime.combine(end, time.min, JAKARTA),
                    state="handover",
                )
            )
            db.add(
                EmployeeDailyShift(
                    organization_id=org,
                    employee_id=person,
                    work_date=start + timedelta(days=2),
                    shift_id=None,
                )
            )
            published = start + timedelta(days=1)
            shift = Shift(
                organization_id=org,
                office_id=old,
                code="EARLY",
                name="Pagi",
                start_time=time(7),
                end_time=time(15),
            )
            db.add(shift)
            await db.flush()
            db.add(
                EmployeeDailyShift(
                    organization_id=org,
                    employee_id=person,
                    work_date=published,
                    shift_id=shift.id,
                )
            )
            db.add(
                ShiftScheduleWeek(
                    organization_id=org,
                    office_id=old,
                    status="published",
                    week_start=published - timedelta(days=published.weekday()),
                )
            )
            schedule = WorkSchedule(
                organization_id=org,
                name="Kalender",
                code="HIST67",
                schedule_type="fixed",
                effective_from=start,
                effective_until=end,
                timezone="Asia/Jakarta",
            )
            db.add(schedule)
            await db.flush()
            db.add(
                EmployeeScheduleAssignment(
                    organization_id=org,
                    employee_id=person,
                    schedule_id=schedule.id,
                    effective_from=start,
                    effective_until=end,
                )
            )
            for day in range(7):
                db.add(
                    WorkScheduleDay(
                        organization_id=org,
                        schedule_id=schedule.id,
                        weekday=day,
                        start_time=time(8),
                        end_time=time(16),
                    )
                )
            await db.commit()

    asyncio.run(transfer())
    for site, expected, absent in ((old, 2, 1), (new, 1, 1), (None, 3, 2)):
        params = {"date_from": str(start), "date_to": str(end), "include_detail": True}
        if site:
            params["office_id"] = str(site)
        response = client.get("/api/v1/reports/attendance", headers=admin, params=params)
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["summary"]["expected"] == expected
        assert data["summary"]["absent"] == absent
        assert len(data["detail"]["people"]) == 1
        assert {r["office_id"] for r in data["detail"]["entries"]} == (
            {str(site)} if site else {str(old), str(new)}
        )
        if site == old:
            entries = data["detail"]["entries"]
            assert [item["code"] for item in entries].count("L") == 1
            assert {item["shift"] for item in entries} == {None, "Pagi"}
            assert data["detail"]["people"][0]["worked_days"] == 1
            assert data["detail"]["people"][0]["work_minutes"] == 465
