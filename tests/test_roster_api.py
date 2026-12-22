import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError
from app.models.entities import AttendanceRecord, EmployeeOffice, RosterAssignment, VisitorLog
from app.roster.service import ensure_handover_for_checkout, sync_roster_attendance
from tests.conftest import auth_headers, engine, secondary_headers


def _post_payload(office_id, code="pos-a"):
    return {"office_id": office_id, "name": "Pos Gerbang", "code": code, "service_line": "security"}


def test_admin_creates_roster_post_and_rejects_duplicate_code(client, seed, employee):
    headers = auth_headers(client)
    office_id = employee["office_id"]

    created = client.post("/api/v1/roster/posts", json=_post_payload(office_id), headers=headers)
    assert created.status_code == 201, created.text
    assert created.json()["code"] == "POS-A"

    duplicate = client.post("/api/v1/roster/posts", json=_post_payload(office_id), headers=headers)
    assert duplicate.status_code == 409, duplicate.text

    listed = client.get(f"/api/v1/roster/posts?office_id={office_id}", headers=headers)
    assert listed.status_code == 200, listed.text
    assert [post["code"] for post in listed.json()] == ["POS-A"]


def test_employee_cannot_create_roster_post(client, seed, employee):
    response = client.post(
        "/api/v1/roster/posts", json=_post_payload(employee["office_id"]), headers=employee["headers"],
    )
    assert response.status_code == 403, response.text


def test_handover_requires_incoming_acceptance_and_shows_active_visitors(client, seed, employee):
    headers = auth_headers(client)
    office_id = UUID(employee["office_id"])
    outgoing_id = UUID(employee["employee_id"])
    incoming_headers = secondary_headers(client, seed, email="incoming-guard@example.com", roles=["employee"])
    incoming_id = UUID(client.get("/api/v1/auth/permissions", headers=incoming_headers).json()["employee_id"])
    post = client.post("/api/v1/roster/posts", headers=headers, json={
        **_post_payload(str(office_id)), "require_handover_for_checkout": True,
    })
    assert post.status_code == 201, post.text
    post_id = UUID(post.json()["id"])
    now = datetime.now(timezone.utc)

    async def prepare():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            org_id = seed["org"].id
            db.add(EmployeeOffice(employee_id=incoming_id, office_id=office_id, organization_id=org_id))
            rows = []
            for index, employee_id in enumerate([outgoing_id, incoming_id]):
                start = now - timedelta(hours=9 - index * 8)
                assignment = RosterAssignment(
                    organization_id=org_id, office_id=office_id, post_id=post_id, employee_id=employee_id,
                    duty_date=now.date(), planned_start=start, planned_end=start + timedelta(hours=8),
                    service_line="security", status="assigned",
                )
                record = AttendanceRecord(
                    organization_id=org_id, office_id=office_id, employee_id=employee_id,
                    attendance_type="check_in", status="active", occurred_at=start,
                    idempotency_key=f"handover-in-{index}", attendance_date=now.date(),
                    actual_check_in=start, check_in_status="accepted", attendance_status="present",
                )
                db.add_all([assignment, record])
                await db.flush()
                await sync_roster_attendance(db, record)
                assert assignment.status == "checked_in"
                assert assignment.attendance_record_id == record.id
                rows.append((assignment.id, record.id))
            db.add(VisitorLog(organization_id=org_id, office_id=office_id, visitor_name="Tamu Uji", purpose="Rapat"))
            await db.commit()
            return rows[0]

    assignment_id, record_id = asyncio.run(prepare())
    outgoing_headers = employee["headers"]
    path = f"/api/v1/roster/assignments/{assignment_id}/handover"
    cards = client.get("/api/v1/roster/handovers", headers=outgoing_headers)
    assert cards.status_code == 200, cards.text
    card = next(item for item in cards.json() if item["assignment_id"] == str(assignment_id))
    assert card["can_submit"] and card["visitors"][0]["name"] == "Tamu Uji"
    submitted = client.post(path, headers=outgoing_headers, json={"action": "submit"})
    assert submitted.status_code == 200, submitted.text
    assert client.post(path, headers=outgoing_headers, json={"action": "accept"}).status_code == 403

    async def validate_checkout():
        async with AsyncSession(engine) as db:
            record = await db.get(AttendanceRecord, record_id)
            return await ensure_handover_for_checkout(
                db, None, attendance_record=record, office=SimpleNamespace(id=office_id),
            )

    with pytest.raises(ConflictError, match="incoming guard must accept"):
        asyncio.run(validate_checkout())
    assert client.post(path, headers=incoming_headers, json={"action": "correct", "notes": "Periksa daftar tamu"}).status_code == 200
    assert client.post(path, headers=outgoing_headers, json={"action": "submit", "notes": "Sudah diperiksa"}).status_code == 200
    assert client.post(path, headers=incoming_headers, json={"action": "accept"}).status_code == 200
    assert asyncio.run(validate_checkout()).status == "completed"
