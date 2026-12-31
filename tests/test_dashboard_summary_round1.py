import asyncio
import uuid
from datetime import datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord, LeaveAbsence, Office, RosterAssignment, Shift
from tests.conftest import auth_headers, engine
from tests.test_phase6_api import _create_employee, _create_office, _seed_attendance

URL = "/api/v1/admin/dashboard/summary"
JAKARTA = ZoneInfo("Asia/Jakarta")


def _place(client, headers, org_id, employee, office, primary=True):
    response = client.post(
        f"/api/v1/employees/{employee['id']}/offices",
        headers=headers,
        json={"office_id": office["id"], "is_primary": primary},
    )
    assert response.status_code == 201, response.text


def _post(client, headers, office):
    response = client.post("/api/v1/roster/posts", headers=headers, json={
        "office_id": office["id"], "name": "Summary post",
        "code": "SUM-" + uuid.uuid4().hex[:6].upper(), "service_line": "security",
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _assignment(client, headers, org_id, office, post_id, employee, start, end, duty_date, shift_id=None):
    response = client.post("/api/v1/roster/assignments", headers=headers, json={
        "office_id": office["id"], "post_id": post_id, "employee_id": employee["id"],
        "service_line": "security", "duty_date": duty_date.isoformat(),
        "planned_start": start.isoformat(), "planned_end": end.isoformat(),
        **({"shift_id": str(shift_id)} if shift_id else {}),
    })
    assert response.status_code == 201, response.text
    return response.json()


async def _set_policy(office_id: UUID, policy: dict):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        office = await db.get(Office, office_id)
        office.scheduling_policy = policy
        await db.commit()


async def _set_attendance_status(record_id, attendance_status, approval_status):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        record = await db.get(AttendanceRecord, record_id)
        record.attendance_status = attendance_status
        record.approval_status = approval_status
        await db.commit()


async def _add_leave(org_id, employee_id, day):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        db.add(LeaveAbsence(
            organization_id=org_id, employee_id=employee_id, start_date=day, end_date=day,
            leave_type="annual", source="test", external_reference=uuid.uuid4().hex, status="approved",
        ))
        await db.commit()


async def _find_record(office_id, employee_id, day):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        return (await db.scalars(select(AttendanceRecord).where(
            AttendanceRecord.office_id == office_id,
            AttendanceRecord.employee_id == employee_id,
            AttendanceRecord.attendance_date == day,
        ))).first()


def test_running_shift_uses_staffing_target_and_approved_leave_keeps_shortfall(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()

    shift = Shift(office_id=office["id"], organization_id=org_id, name="Running", code="RUN-" + uuid.uuid4().hex[:6],
                  start_time=start.time(), end_time=end.time())
    async def add_shift():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(shift)
            await db.commit()
    asyncio.run(add_shift())

    employees = [_create_employee(client, headers, org_id) for _ in range(3)]
    for employee in employees:
        _place(client, headers, org_id, employee, office)
    assignments = [
        _assignment(client, headers, org_id, office, _post(client, headers, office), employee, start, end, day, shift.id)
        for employee in employees
    ]
    _seed_attendance(org_id, employees[0]["id"], office["id"], day)
    record = asyncio.run(_find_record(office["id"], employees[0]["id"], day))
    async def link_and_seed():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(RosterAssignment, uuid.UUID(assignments[0]["id"]))
            row.attendance_record_id = record.id
            await db.commit()
    asyncio.run(link_and_seed())
    asyncio.run(_add_leave(org_id, employees[1]["id"], day))
    asyncio.run(_set_policy(UUID(office["id"]), {"staffing_targets": [{
        "service_line": "security", "shift_id": str(shift.id), "minimum_people": 3,
    }]}))

    response = client.get(URL, headers=headers, params={"office_id": office["id"]})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["snapshot_timezone"] == "Asia/Jakarta"
    assert data["running_shift"]["basis"] == "staffing_target"
    assert data["running_shift"]["need"] == 3
    assert data["running_shift"]["filled"] == 1
    assert data["running_shift"]["shortfall"] == 2
    assert data["running_shift"]["on_leave"] == 1
    assert data["running_shift"]["not_checked_in"] == 1
    assert data["kpis"]["kekurangan_personel"] == 2
    assert data["kpis"]["belum_check_in"] == 1
    assert data["kpis"]["izin_sakit_cuti"] == 1
    assert data["alerts"][0]["severity"] == "kritis"
    assert "2 kekurangan personel" in data["alerts"][0]["title"]
    assert data["alerts"][0]["target"] == "shortfall"
    assert data["alerts"][0]["shortfall_by_service"] == {"security": 2}
    assert any(alert["severity"] == "tinggi" and "belum check-in" in alert["title"] for alert in data["alerts"])
    assert data["unavailable_signals"] == []
    site = data["site_attendance"][0]
    assert site["status"] == "kekurangan"
    assert site["status_label"] == "Kekurangan personel"
    assert site["latitude"] == office["latitude"] or site["latitude"] == 0.0
    assert site["timezone"] == "Asia/Jakarta"


def test_pending_review_does_not_fill_and_fallback_basis(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    employees = [_create_employee(client, headers, org_id) for _ in range(2)]
    for employee in employees:
        _place(client, headers, org_id, employee, office)
    assignments = [
        _assignment(client, headers, org_id, office, _post(client, headers, office), employee, start, end, day)
        for employee in employees
    ]
    for employee, assignment in zip(employees, assignments):
        _seed_attendance(org_id, employee["id"], office["id"], day)
        record = asyncio.run(_find_record(office["id"], employee["id"], day))
        async def link():
            async with AsyncSession(engine, expire_on_commit=False) as db:
                row = await db.get(RosterAssignment, uuid.UUID(assignment["id"]))
                row.attendance_record_id = record.id
                await db.commit()
        asyncio.run(link())
    first_record = asyncio.run(_find_record(office["id"], employees[0]["id"], day))
    asyncio.run(_set_attendance_status(first_record.id, "pending_review", "pending"))

    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert data["running_shift"]["basis"] == "scheduled_shift"
    assert data["running_shift"]["need"] == 2
    assert data["running_shift"]["filled"] == 1
    assert data["running_shift"]["shortfall"] == 1
    assert data["roster"]["rate"] is not None
    assert any(alert["severity"] == "sedang" and "menunggu tinjauan" in alert["title"] for alert in data["alerts"])


def test_overnight_shift_in_site_timezone_and_sections(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    post_id = _post(client, headers, office)
    async def set_wita():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(Office, uuid.UUID(office["id"]))
            row.timezone = "Asia/Makassar"
            await db.commit()
    asyncio.run(set_wita())
    now = datetime.now(JAKARTA)
    wita = now.astimezone(ZoneInfo("Asia/Makassar"))
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    _assignment(client, headers, org_id, office, post_id, employee,
                now - timedelta(hours=1), now + timedelta(hours=2),
                (wita - timedelta(days=1)).date())

    live = client.get(URL, headers=headers, params={"office_id": office["id"], "section": "live"})
    assert live.status_code == 200, live.text
    data = live.json()
    assert data["snapshot_timezone"] == "Asia/Makassar"
    assert data["roster"]["scheduled"] == 0
    assert data["roster_rows"] == []
    for status in ("running", "not_checked_in_overdue"):
        running = client.get(URL, headers=headers, params={
            "office_id": office["id"], "section": "live", "roster_status": status,
        }).json()
        assert len(running["roster_rows"]) == 1
        assert running["roster_rows"][0]["status"] == "not_checked_in"
        assert "employee_id" not in running["roster_rows"][0]
    assert data["running_shift"]["need"] == 1
    assert data["site_attendance"][0]["status"] == "kekurangan"
    assert data["site_attendance"][0]["local_date"] == wita.date().isoformat()
    assert "attendance" not in data
    assert data["kpis"]["belum_check_in"] == 1

    queue = client.get(URL, headers=headers, params={"section": "queue"}).json()
    assert "kpis" not in queue
    assert queue["alerts"] == []
    trends = client.get(URL, headers=headers, params={"section": "trends"}).json()
    assert len(trends["attendance"]) == 7
    assert "kpis" not in trends

    assert client.get(URL, headers=headers, params={"target_date": (now.date() + timedelta(days=1)).isoformat()}).status_code == 422
    assert client.get(URL, headers=headers, params={"target_date": (now.date() - timedelta(days=100)).isoformat()}).status_code == 422
    past = client.get(URL, headers=headers, params={"target_date": (now.date() - timedelta(days=1)).isoformat()})
    assert past.status_code == 200, past.text
    assert past.json()["snapshot_date"] == (now.date() - timedelta(days=1)).isoformat()
