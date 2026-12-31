import asyncio
import uuid
from datetime import datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceEvent, AttendanceRecord, Office, Shift
from app.phase6.schemas import DashboardSummaryResponse
from tests.conftest import auth_headers, engine
from tests.test_phase6_api import _create_employee, _create_office, _seed_attendance
from tests.test_dashboard_summary_round1 import (
    URL, JAKARTA, _assignment, _find_record, _place, _post, _set_policy,
)
from tests.test_dashboard_summary_round2 import _add_shift, _link_record


def _set_office_timezone(office_id: UUID | str, zone: str):
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            row = await db.get(Office, UUID(str(office_id)))
            row.timezone = zone
            await db.commit()
    asyncio.run(run())


def _record_uuid(office_id: UUID | str, employee_id: UUID | str, day):
    record = asyncio.run(_find_record(UUID(str(office_id)), UUID(str(employee_id)), day))
    return record.id


def _add_event_at(org_id, employee_id, record_id, timestamp: datetime):
    event = AttendanceEvent(
        organization_id=org_id, employee_id=employee_id, attendance_record_id=record_id,
        event_type="check_in", event_timestamp=timestamp, server_received_at=timestamp,
        geofence_status="inside", idempotency_key=uuid.uuid4().hex,
    )
    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            db.add(event)
            await db.commit()
    asyncio.run(run())
    return event.id


def _make_running_shift(client, headers, org_id, office, shift=None, start=None, end=None):
    now = datetime.now(JAKARTA)
    start = start or now - timedelta(hours=1)
    end = end or now + timedelta(hours=2)
    day = now.date()
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    assignment = _assignment(
        client, headers, org_id, office, _post(client, headers, office),
        employee, start, end, day, str(shift) if shift else None,
    )
    return employee, assignment, day


def test_office_id_filter_scopes_site_details_running_and_alerts(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office_a = _create_office(client, headers, org_id)
    office_b = _create_office(client, headers, org_id)
    office_c = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    shift = _add_shift(org_id, office_a, start, end)

    emp_a, assignment_a, _ = _make_running_shift(client, headers, org_id, office_a, shift, start, end)
    _seed_attendance(org_id, emp_a["id"], office_a["id"], day)
    _link_record(assignment_a["id"], _record_uuid(UUID(office_a["id"]), UUID(emp_a["id"]), day))
    asyncio.run(_set_policy(UUID(office_a["id"]), {"staffing_targets": [
        {"service_line": "security", "shift_id": str(shift), "minimum_people": 2},
    ]}))

    # Emp B tetap berjalan tanpa check-in; lokasi C sengaja tanpa shift aktif.
    shift = _add_shift(org_id, office_b, start, end)
    _make_running_shift(client, headers, org_id, office_b, shift, start, end)
    asyncio.run(_set_policy(UUID(office_b["id"]), {"staffing_targets": [
        {"service_line": "security", "shift_id": str(shift), "minimum_people": 1},
    ]}))

    all_data = client.get(URL, headers=headers).json()
    assert {site["id"] for site in all_data["site_attendance"]} == {
        office_a["id"], office_b["id"], office_c["id"],
    }
    assert next(site for site in all_data["site_attendance"] if site["id"] == office_c["id"])["status"] == "tanpa_shift_aktif"
    assert len([alert for alert in all_data["alerts"] if alert["id"].startswith("shortfall-")]) == 2

    filtered = client.get(URL, headers=headers, params={"office_id": office_a["id"]})
    assert filtered.status_code == 200, filtered.text
    data = filtered.json()
    assert data["unavailable_signals"] == []
    DashboardSummaryResponse.model_validate(data)

    assert [site["id"] for site in data["site_attendance"]] == [office_a["id"]]
    assert all(site["status"] != "tanpa_shift_aktif" for site in data["site_attendance"])
    assert data["running_shift"]["need"] == 2
    assert data["running_shift"]["filled"] == 1
    assert data["running_shift"]["shortfall"] == 1
    assert data["running_shift"]["not_checked_in"] == 0
    assert data["kpis"]["belum_check_in"] == 0
    assert data["kpis"]["belum_check_in_melewati_toleransi"] == 0

    site = data["site_attendance"][0]
    assert (site["need"], site["filled"], site["shortfall"]) == (
        data["running_shift"]["need"],
        data["running_shift"]["filled"],
        data["running_shift"]["shortfall"],
    )
    assert [alert["id"] for alert in data["alerts"] if alert["id"].startswith("shortfall-")] == [
        f"shortfall-{office_a['id']}",
    ]
    assert not any(
        alert["id"] == "not-checked-in" for alert in data["alerts"]
    ), "unselected office's missing check-in must not leak into filtered alerts"


def test_destination_specific_slot_not_consumed_by_unrelated_present_worker(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    shift_id = _add_shift(org_id, office, start, end)
    post_generic, post_destination = [_post(client, headers, office) for _ in range(2)]
    employees = [_create_employee(client, headers, org_id) for _ in range(2)]
    for employee in employees:
        _place(client, headers, org_id, employee, office)
    generic_assignment = _assignment(
        client, headers, org_id, office, post_generic,
        employees[0], start, end, day, shift_id,
    )
    destination_assignment = _assignment(
        client, headers, org_id, office, post_destination,
        employees[1], start, end, day, shift_id,
    )
    _seed_attendance(org_id, employees[0]["id"], office["id"], day)
    _link_record(generic_assignment["id"], _record_uuid(UUID(office["id"]), UUID(employees[0]["id"]), day))

    # Slot spesifik tujuan sengaja didahulukan agar bug alokasi berurutan terlihat.
    asyncio.run(_set_policy(UUID(office["id"]), {"staffing_targets": [
        {"service_line": "security", "shift_id": str(shift_id),
         "destination_id": post_destination, "minimum_people": 1},
        {"service_line": "security", "shift_id": str(shift_id), "minimum_people": 1},
    ]}))
    partial = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    DashboardSummaryResponse.model_validate(partial)
    assert partial["running_shift"]["basis"] == "staffing_target"
    assert partial["running_shift"]["need"] == 2
    assert partial["running_shift"]["filled"] == 1
    assert partial["running_shift"]["shortfall"] == 1
    assert partial["running_shift"]["coverage_pct"] == 50.0
    assert partial["kpis"]["pemenuhan_shift_berjalan"] == 50.0
    assert partial["site_attendance"][0]["status"] == "kekurangan"

    # Pekerja yang benar-benar berada di tujuan spesifik mengisi slot tersebut.
    _seed_attendance(org_id, employees[1]["id"], office["id"], day)
    _link_record(destination_assignment["id"], _record_uuid(UUID(office["id"]), UUID(employees[1]["id"]), day))
    populated = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    assert populated["running_shift"]["need"] == 2
    assert populated["running_shift"]["filled"] == 2
    assert populated["running_shift"]["shortfall"] == 0
    assert populated["site_attendance"][0]["status"] == "terpenuhi"


def test_belum_check_in_distinguishes_overdue_subset(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(minutes=10), now + timedelta(hours=2)
    day = now.date()
    shift_grace = _add_shift(org_id, office, start, end, grace=30)
    shift_overdue = _add_shift(org_id, office, start, end, grace=0)
    emp_grace = _create_employee(client, headers, org_id)
    emp_overdue = _create_employee(client, headers, org_id)
    for employee in (emp_grace, emp_overdue):
        _place(client, headers, org_id, employee, office)
    _assignment(client, headers, org_id, office, _post(client, headers, office),
                emp_grace, start, end, day, shift_grace)
    _assignment(client, headers, org_id, office, _post(client, headers, office),
                emp_overdue, start, end, day, shift_overdue)

    data = client.get(URL, headers=headers, params={"office_id": office["id"]}).json()
    DashboardSummaryResponse.model_validate(data)
    assert data["running_shift"]["not_checked_in"] == 2
    assert data["running_shift"]["not_checked_in_overdue"] == 1
    assert data["kpis"]["belum_check_in"] == 2
    assert data["kpis"]["belum_check_in_melewati_toleransi"] == 1
    alert = next(alert for alert in data["alerts"] if alert["id"] == "not-checked-in")
    assert alert["roster_status"] == "not_checked_in_overdue"
    filtered = client.get(URL, headers=headers, params={
        "office_id": office["id"], "sections": "live", "roster_status": alert["roster_status"],
    }).json()
    assert len(filtered["roster_rows"]) == 1
    assert filtered["running_shift"]["not_checked_in"] == 2
    assert alert["severity"] == "tinggi"
    assert "1 shift berjalan belum check-in melewati toleransi" in alert["title"]
    assert data["unavailable_signals"] == []


def test_recent_activity_uses_each_site_local_day_boundary(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office_wib = _create_office(client, headers, org_id)
    office_kiritimati = _create_office(client, headers, org_id)
    _set_office_timezone(UUID(office_kiritimati["id"]), "Pacific/Kiritimati")
    kiritimati = ZoneInfo("Pacific/Kiritimati")
    now = datetime.now(JAKARTA)
    day = now.date()
    start = day - timedelta(days=6)

    employee_wib = _create_employee(client, headers, org_id)
    employee_kiritimati = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee_wib, office_wib)
    _place(client, headers, org_id, employee_kiritimati, office_kiritimati)
    _seed_attendance(org_id, employee_wib["id"], office_wib["id"], day)
    _seed_attendance(org_id, employee_kiritimati["id"], office_kiritimati["id"], day)
    record_wib = _record_uuid(UUID(office_wib["id"]), UUID(employee_wib["id"]), day)
    record_kiritimati = _record_uuid(UUID(office_kiritimati["id"]), UUID(employee_kiritimati["id"]), day)

    # 00:30 waktu setempat di hari mulai cakupan: untuk Kiritimati ini lebih awal
    # dari tengah malam Asia/Jakarta pada tanggal mulai yang sama.
    event_wib_at = datetime.combine(start, time(0, 30), JAKARTA)
    event_kiritimati_at = datetime.combine(start, time(0, 30), kiritimati)
    assert event_kiritimati_at < datetime.combine(start, time.min, JAKARTA)
    event_wib_id = _add_event_at(org_id, UUID(employee_wib["id"]), record_wib, event_wib_at)
    event_kiritimati_id = _add_event_at(
        org_id, UUID(employee_kiritimati["id"]), record_kiritimati, event_kiritimati_at,
    )

    data = client.get(URL, headers=headers).json()
    activity_ids = {item["id"] for item in data["recent_activity"]}
    assert str(event_kiritimati_id) in activity_ids
    assert str(event_wib_id) in activity_ids
    assert data["unavailable_signals"] == []

    snapshot = day - timedelta(days=2)
    midnight = datetime.combine(snapshot + timedelta(days=1), time.min, kiritimati)
    excluded = _add_event_at(org_id, UUID(employee_kiritimati["id"]), record_kiritimati, midnight)
    included = _add_event_at(org_id, UUID(employee_wib["id"]), record_wib, midnight)
    historical = client.get(URL, headers=headers, params={
        "sections": "queue", "target_date": snapshot.isoformat(), "activity_page": 1,
    }).json()
    ids = {item["id"] for item in historical["recent_activity"]}
    assert str(included) in ids
    assert str(excluded) not in ids
    assert historical["alerts"] == []
    beyond = client.get(URL, headers=headers, params={
        "sections": "queue", "target_date": snapshot.isoformat(), "activity_page": 2,
    }).json()
    assert beyond["recent_activity"] == []
    assert beyond["activity_pages"] == historical["activity_pages"] == 1


def test_rejected_activity_retains_scope_and_original_service(client, seed):
    from urllib.parse import urlsplit, parse_qs
    from app.models.entities import Employee

    headers = auth_headers(client)
    org = seed["org"].id
    office = _create_office(client, headers, org)
    employee = _create_employee(client, headers, org)
    _place(client, headers, org, employee, office)
    today = datetime.now(JAKARTA).date()
    day = today - timedelta(days=2)
    _seed_attendance(org, employee["id"], office["id"], day)
    record = _record_uuid(UUID(office["id"]), UUID(employee["id"]), day)
    event = _add_event_at(org, UUID(employee["id"]), record, datetime.combine(day, time(9), JAKARTA))

    async def transfer():
        async with AsyncSession(engine) as db:
            (await db.get(Employee, UUID(employee["id"]))).service_line = "driver"
            (await db.get(AttendanceRecord, record)).service_line_at_entry = "manpower"
            (await db.get(AttendanceEvent, event)).rejection_reason = "Test"
            await db.commit()

    asyncio.run(transfer())
    scope = dict(organization_id=str(org), office_id=office["id"], service_line="manpower")
    result = client.get(URL, headers=headers, params=scope).json()
    assert result["attendance"][-3]["present"] == 1
    alert = next(a for a in result["alerts"] if a["id"] == "rejected-activity")
    params = {k: v[0] for k, v in parse_qs(urlsplit(alert["href"]).query).items()}
    assert params.items() >= scope.items()
    assert params["date_from"] == str(today - timedelta(days=6))
    params["date_to"] = params.pop("date")
    records = client.get("/api/v1/attendance/records", headers=headers, params=params)
    assert records.status_code == 200, records.text
    assert [r["id"] for r in records.json()["items"]] == [str(record)]
    result = client.get(URL, headers=headers, params=scope | {"service_line": "driver"}).json()
    assert result["attendance"][-3]["present"] == 0
