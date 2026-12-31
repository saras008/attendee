import asyncio
import uuid
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import Employee, EmployeeOffice, Office, RosterAssignment, RosterPost
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_phase6_api import _create_employee, _create_office, _seed_attendance
from tests.test_dashboard_summary_round1 import URL, JAKARTA, _place, _post

LIVE_KEYS = {"active_employees", "employment", "roster", "roster_rows", "roster_pages", "roster_details_allowed",
             "site_attendance", "running_shift", "kpis", "alerts", "unavailable_signals",
             "has_unfinished_shifts", "final_day"}
QUEUE_KEYS = {"leave_pending", "leave_queue", "recent_activity", "activity_pages", "alerts"}
TRENDS_KEYS = {"period_start", "previous_start", "attendance", "comparison"}
BASE_KEYS = {"generated_at", "snapshot_date", "snapshot_timezone", "organizations", "sites",
             "sites_with_different_local_date", "is_historical"}


def _seed_many(client, headers, org_id, count, offices_count=1):
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    day = now.date()
    office_ids = []
    employee_ids = []

    async def run():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            for index in range(offices_count):
                office = Office(
                    organization_id=org_id, name=f"Bulk site {index}", code="BK-" + uuid.uuid4().hex[:6].upper(),
                    latitude=-6.2, longitude=106.8, geofence_radius=100,
                )
                db.add(office)
                await db.flush()
                office_ids.append(office.id)
            for index in range(count):
                employee = Employee(
                    organization_id=org_id, employee_number="BK-E-" + uuid.uuid4().hex[:8],
                    full_name=f"Petugas {index + 1}", email=f"bulk-{uuid.uuid4().hex[:8]}@example.com",
                    service_line="security",
                )
                db.add(employee)
                await db.flush()
                employee_ids.append(employee.id)
                office_id = office_ids[index % offices_count]
                db.add(EmployeeOffice(employee_id=employee.id, office_id=office_id,
                                      organization_id=org_id, is_primary=True))
                post = RosterPost(
                    organization_id=org_id, office_id=office_id,
                    name=f"Post {index}", code="BK-P-" + uuid.uuid4().hex[:6].upper(),
                    service_line="security",
                )
                db.add(post)
                await db.flush()
                db.add(RosterAssignment(
                    organization_id=org_id, office_id=office_id, post_id=post.id,
                    employee_id=employee.id, service_line="security", duty_date=day,
                    planned_start=start, planned_end=end, status="assigned",
                ))
            await db.commit()
    asyncio.run(run())
    return office_ids, employee_ids, day


def test_sections_partial_payload_and_validation(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    employee = _create_employee(client, headers, org_id)
    _place(client, headers, org_id, employee, office)
    now = datetime.now(JAKARTA)
    _seed_attendance(org_id, employee["id"], office["id"], now.date())

    live = client.get(URL, headers=headers, params={"sections": "live"}).json()
    assert set(live) == BASE_KEYS | LIVE_KEYS
    assert live["kpis"]["hadir_tercatat"] == 1
    queue = client.get(URL, headers=headers, params={"sections": "queue"}).json()
    assert set(queue) == BASE_KEYS | QUEUE_KEYS
    assert len(queue["recent_activity"]) == 1
    trends = client.get(URL, headers=headers, params={"sections": "trends"}).json()
    assert set(trends) == BASE_KEYS | TRENDS_KEYS
    assert len(trends["attendance"]) == 7
    combined = client.get(URL, headers=headers, params={"sections": "live,queue"}).json()
    assert (LIVE_KEYS | QUEUE_KEYS) <= set(combined)
    assert "attendance" not in combined
    assert client.get(URL, headers=headers, params={"sections": "unknown"}).status_code == 422
    assert "kpis" in client.get(URL, headers=headers, params={"section": "live"}).json()


def test_roster_rows_paginated_and_alerts_capped(client, seed):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office_ids, _, _ = _seed_many(client, headers, org_id, 55, offices_count=1)
    first = client.get(URL, headers=headers, params={"office_id": str(office_ids[0]), "sections": "live"}).json()
    assert len(first["roster_rows"]) == 50
    assert first["roster_pages"] == 2
    assert first["has_unfinished_shifts"] is True
    second = client.get(URL, headers=headers, params={"office_id": str(office_ids[0]), "sections": "live", "roster_page": 2}).json()
    assert len(second["roster_rows"]) == 5
    assert second["has_unfinished_shifts"] is True
    assert client.get(URL, headers=headers, params={"roster_page": 99}).json()["roster_rows"] == []

    assert first["roster_details_allowed"]
    assert client.get(URL, headers=headers, params={"roster_status": "invalid"}).status_code == 422

    async def move_one_to_future():
        async with AsyncSession(engine) as db:
            assignment = (await db.scalars(select(RosterAssignment).where(
                RosterAssignment.office_id == office_ids[0],
            ))).first()
            assignment.planned_start = datetime.now(JAKARTA) + timedelta(minutes=10)
            await db.commit()
    asyncio.run(move_one_to_future())
    selected = client.get(URL, headers=headers, params={
        "office_id": str(office_ids[0]), "sections": "live", "roster_status": "not_started",
    }).json()
    assert selected["roster"]["scheduled"] == 55
    assert selected["roster"]["not_started"] == selected["roster_pages"] == 1
    assert [row["status"] for row in selected["roster_rows"]] == ["not_started"]

    many_offices, _, _ = _seed_many(client, headers, org_id, 22, offices_count=22)
    alerts = client.get(URL, headers=headers, params={"sections": "live"}).json()["alerts"]
    assert len(alerts) <= 20
    assert len(many_offices) == 22


def test_employee_names_redacted_without_employees_read(client, seed, monkeypatch):
    headers = auth_headers(client)
    org_id = seed["org"].id
    office = _create_office(client, headers, org_id)
    roleless = secondary_headers(client, seed, email="roleless@example.com", roles=[])
    now = datetime.now(JAKARTA)
    start, end = now - timedelta(hours=1), now + timedelta(hours=2)
    post_id = _post(client, headers, office)

    async def find_roleless_employee():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            return (await db.scalars(select(Employee).where(Employee.email == "roleless@example.com"))).first()
    employee = asyncio.run(find_roleless_employee())
    assert employee is not None
    _place(client, headers, org_id, {"id": str(employee.id)}, office)
    response = client.post("/api/v1/roster/assignments", headers=headers, json={
        "office_id": office["id"], "post_id": post_id, "employee_id": str(employee.id),
        "service_line": "security", "duty_date": now.date().isoformat(),
        "planned_start": start.isoformat(), "planned_end": end.isoformat(),
    })
    assert response.status_code == 201, response.text
    _seed_attendance(org_id, employee.id, office["id"], now.date())

    params = {"office_id": office["id"], "sections": "live,queue"}
    assert client.get(URL, headers=roleless, params=params).status_code == 403

    # Keep the independent redaction check even when no roleless user can open the dashboard.
    monkeypatch.setattr("app.phase6.dashboard_summary.EMPLOYEE_READ_ROLES", frozenset())
    monkeypatch.setattr("app.phase6.summary_roster.EMPLOYEE_READ_ROLES", frozenset())
    data = client.get(URL, headers=headers, params=params).json()
    assert data["roster_rows"]
    assert all(row["employee_name"] == "Petugas" for row in data["roster_rows"])
    assert all(item["employee_name"] == "Petugas" for item in data["recent_activity"])

def test_restricted_roster_never_exposes_detail_pages():
    from app.permissions.context import SQUAD_LEADER, TenantContext
    from app.phase6.summary_roster import roster_details

    ctx = TenantContext(user=None, roles={SQUAD_LEADER})
    for selection in ("scheduled", "running", "not_checked_in_overdue"):
        assert roster_details(ctx, [{}], [{}], selection, 1, datetime.now(JAKARTA)) == {
            "roster_details_allowed": False, "roster_rows": [], "roster_pages": 0,
        }
