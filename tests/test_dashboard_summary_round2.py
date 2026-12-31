import asyncio
import uuid
from datetime import datetime, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceEvent, LeaveAbsence, LeaveRequest, Office, RosterAssignment, Shift
from tests.conftest import auth_headers, engine
from tests.test_phase6_api import _create_employee, _create_office, _seed_attendance
from tests.test_dashboard_summary_round1 import (
    URL, JAKARTA, _add_leave, _assignment, _find_record, _place, _post, _set_policy,
)


def _add_shift(org_id, office, start, end, code=None, grace=0):
    shift = Shift(
        office_id=office["id"], organization_id=org_id, name="Round2 shift", code=code or "R2-" + uuid.uuid4().hex[:6],
        start_time=start.time(), end_time=end.time(), grace_period_minutes=grace,
    )
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(shift)
            await db.commit()
    asyncio.run(run())
    return shift.id


def _link_record(assignment_id, record_id):
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(RosterAssignment, UUID(assignment_id))
            row.attendance_record_id = record_id
            await db.commit()
    asyncio.run(run())


def _set_grace(shift_id, grace):
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(Shift, shift_id)
            row.grace_period_minutes = grace
            await db.commit()
    asyncio.run(run())


def _set_timezone(office_id, zone):
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(Office, UUID(office_id))
            row.timezone = zone
            await db.commit()
    asyncio.run(run())


def _add_pending_leave_request(org_id, employee_id, day):
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(LeaveRequest(
                organization_id=org_id, employee_id=employee_id, leave_type="annual",
                start_date=day, end_date=day, days=1, status="pending",
                supervisor_reviewed_at=datetime.now(timezone.utc),
                supervisor_reviewed_by=uuid.uuid4(),
            ))
            await db.commit()
    asyncio.run(run())


def _add_rejected_event(org_id, employee_id, office_id, record_id, day):
    now = datetime.now(timezone.utc)
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(AttendanceEvent(
                organization_id=org_id, employee_id=employee_id, attendance_record_id=record_id,
                event_type="check_in", event_timestamp=now, server_received_at=now,
                geofence_status="inside", idempotency_key=uuid.uuid4().hex,
                rejection_reason="Bukti tidak memenuhi kebijakan",
            ))
            await db.commit()
    asyncio.run(run())


def test_overlapping_shifts_and_destination_targets_count_each_slot_once(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    shift_a = _add_shift(org_id, office, start, end)
    shift_b = _add_shift(org_id, office, start, end)
    post_a, post_b, post_vacant = [_post(client, headers, office) for _ in range(3)]
    employees = [_create_employee(client, headers, org_id) for _ in range(3)]
    for employee in employees:
        _place(client, headers, org_id, employee, office)
    assignment_a = _assignment(client, headers, org_id, office, post_a, employees[0], start, end, day, shift_a)
    assignment_b = _assignment(client, headers, org_id, office, post_b, employees[1], start, end, day, shift_b)
    assignment_extra = _assignment(client, headers, org_id, office, _post(client, headers, office),
                                   employees[2], start, end, day, shift_a)
    for employee, assignment in zip(employees, [assignment_a, assignment_b, assignment_extra]):
        _seed_attendance(org_id, employee["id"], office["id"], day)
        _link_record(assignment["id"], asyncio.run(_find_record(office["id"], employee["id"], day)).id)
    asyncio.run(_set_policy(UUID(office["id"]), {"staffing_targets": [
        {"service_line": "security", "shift_id": str(shift_a), "minimum_people": 1},
        {"service_line": "security", "shift_id": str(shift_b), "destination_id": post_b, "minimum_people": 1},
        {"service_line": "security", "shift_id": str(shift_b), "destination_id": post_vacant, "minimum_people": 1},
    ]}))

    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert data["running_shift"]["need"] == 3
    assert data["running_shift"]["filled"] == 2
    assert data["running_shift"]["shortfall"] == 1
    assert data["running_shift"]["coverage_pct"] == 66.7
    assert data["kpis"]["pemenuhan_shift_berjalan"] == 66.7
    assert data["site_attendance"][0]["status"] == "kekurangan"

    # Tanpa pos kosong, kelebihan petugas tidak boleh menaikkan pemenuhan di atas 100%.
    asyncio.run(_set_policy(UUID(office["id"]), {"staffing_targets": [
        {"service_line": "security", "shift_id": str(shift_a), "minimum_people": 1},
        {"service_line": "security", "shift_id": str(shift_b), "destination_id": post_b, "minimum_people": 1},
    ]}))
    capped = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert capped["running_shift"]["need"] == 2
    assert capped["running_shift"]["filled"] == 2
    assert capped["running_shift"]["coverage_pct"] == 100
    assert capped["site_attendance"][0]["status"] == "terpenuhi"


def test_pending_review_and_rejected_activity_alerts(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    assignment = _assignment(client, headers, org_id, office, _post(client, headers, office), employee, start, end, day)
    _seed_attendance(org_id, employee["id"], office["id"], day)
    record = asyncio.run(_find_record(office["id"], employee["id"], day))
    _link_record(assignment["id"], record.id)
    async def mark_pending():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(type(record), record.id)
            row.attendance_status = "pending_review"
            row.approval_status = "pending"
            await db.commit()
    asyncio.run(mark_pending())
    _add_rejected_event(org_id, employee["id"], office["id"], record.id, day)

    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    shortfall = next(alert for alert in data["alerts"] if alert["id"].startswith("shortfall-"))
    assert "menunggu tinjauan (belum terisi, bukan alpa)" in shortfall["detail"]
    queue = client.get(URL, headers=headers, params={"office_id": office["id"], "sections": "queue"}).json()
    assert queue["alerts"] == [alert for alert in data["alerts"] if alert["id"] == "rejected-activity"]
    assert any(alert["id"] == "rejected-activity" and alert["severity"] == "sedang" for alert in data["alerts"])


def test_grace_period_defers_check_in_alert(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(minutes=5), now + timedelta(hours=2)
    day = now.date()
    shift_id = _add_shift(org_id, office, start, end, grace=30)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    _assignment(client, headers, org_id, office, _post(client, headers, office), employee, start, end, day, shift_id)

    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert data["running_shift"]["not_checked_in"] == 1
    assert data["running_shift"]["not_checked_in_overdue"] == 0
    assert not any(alert["id"] == "not-checked-in" for alert in data["alerts"])
    assert data["site_attendance"][0]["status"] == "kekurangan"

    _set_grace(shift_id, 0)
    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert data["running_shift"]["not_checked_in_overdue"] == 1
    assert any(alert["id"] == "not-checked-in" and alert["severity"] == "tinggi" for alert in data["alerts"])
    assert data["site_attendance"][0]["status"] == "kekurangan"


def test_sites_with_different_local_date_are_reported(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    utc_hour = datetime.now(timezone.utc).hour
    other_zone = "Pacific/Kiritimati" if 10 <= utc_hour < 17 else "Pacific/Honolulu"
    _set_timezone(office["id"], other_zone)
    local_now = datetime.now(JAKARTA).astimezone(ZoneInfo(other_zone))
    start, end = datetime.now(JAKARTA) - timedelta(hours=1), datetime.now(JAKARTA) + timedelta(hours=2)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    _assignment(client, headers, org_id, office, _post(client, headers, office), employee,
                start, end, local_now.date())

    data = client.get(URL, headers=headers).json()
    assert data["sites_with_different_local_date"] == 1
    assert data["site_attendance"][0]["local_date"] == local_now.date().isoformat()
    assert data["site_attendance"][0]["local_date"] != data["snapshot_date"]
    assert data["site_attendance"][0]["timezone"] == other_zone


def test_pending_leave_request_not_counted_and_historical_final_day(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    yesterday = (now - timedelta(days=1)).date()
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    _assignment(client, headers, org_id, office, _post(client, headers, office), employee,
                start, end, now.date())
    _assignment(client, headers, org_id, office, _post(client, headers, office), employee,
                start - timedelta(days=1), end - timedelta(days=1), yesterday)
    _add_pending_leave_request(org_id, employee["id"], now.date())

    live = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert live["kpis"]["izin_sakit_cuti"] == 0
    assert live["leave_pending"] == 1
    queue = client.get(URL, headers=headers, params={"office_id": office["id"], "sections": "queue"}).json()
    assert [alert["id"] for alert in queue["alerts"]] == ["leave-queue"]
    asyncio.run(_add_leave(org_id, employee["id"], now.date()))
    live = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert live["kpis"]["izin_sakit_cuti"] == 1

    historical = client.get(URL, headers=headers, params={"office_id": office["id"],
                                                          "target_date": yesterday.isoformat()}).json()
    assert historical["is_historical"] is True
    assert historical["running_shift"] is None
    assert historical["kpis"] is None
    assert historical["alerts"] == []
    assert historical["unavailable_signals"] == []
    assert historical["final_day"]["scheduled"] == 1
    assert historical["final_day"]["filled"] == 0
    assert historical["final_day"]["shortfall"] == 1
    assert historical["site_attendance"][0]["status"] == "kekurangan"
    assert historical["site_attendance"][0]["status_label"] == "Kekurangan personel"
