"""Ticket 32, synthetic web reviews and retained time revisions."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import (
    AttendanceCorrectionRequest,
    AttendanceException,
    AttendanceRecord,
    Employee,
    ReportEdition,
    RosterAssignment,
    RosterPost,
)
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_leave_api import _employee_with_account

BASE = "/api/v1/attendance"
QUEUE = BASE + "/time-corrections"
START = datetime(2026, 5, 4, 15, tzinfo=UTC)
END = START + timedelta(hours=8)


@pytest.fixture
def duty(client, seed, employee):
    supervisor = _employee_with_account(
        client, seed, number="TIME-SPV", roles=["supervisor"], office_id=employee["office_id"]
    )
    org = seed["org"].id
    office = UUID(employee["office_id"])
    person = UUID(employee["employee_id"])

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            subject = await db.get(Employee, person)
            subject.manager_id = UUID(supervisor["id"])
            post = RosterPost(organization_id=org, office_id=office, code="P", name="Gate")
            db.add(post)
            await db.flush()
            assignment = RosterAssignment(
                organization_id=org,
                office_id=office,
                employee_id=person,
                post_id=post.id,
                duty_date=START.date(),
                planned_start=START,
                planned_end=END,
                status="checked_in",
            )
            db.add(assignment)
            await db.flush()
            record = AttendanceRecord(
                organization_id=org,
                employee_id=person,
                office_id=office,
                roster_assignment_id=assignment.id,
                attendance_type="check_in",
                status="active",
                occurred_at=START,
                actual_check_in=START,
                scheduled_check_in=START,
                scheduled_check_out=END,
                attendance_date=START.date(),
                attendance_status="present",
                check_in_status="accepted",
                idempotency_key=str(uuid4()),
            )
            db.add(record)
            await db.flush()
            assignment.attendance_record_id = record.id
            return record.id

    key = asyncio.run(arrange())
    return f"{BASE}/records/{key}", supervisor["headers"], key


def proposal(client, url, headers, **changes):
    detail = client.get(url, headers=headers)
    assert detail.status_code == 200, detail.text
    row = detail.json()
    return {
        "original_check_in": row["actual_check_in"],
        "original_check_out": row["actual_check_out"],
        "review_version": row["review_version"],
        "reason": "Buku piket",
        "evidence": "Laporan 42",
        "actual_check_out": END.isoformat(),
        **changes,
    }


def test_missing_exit_and_changed_entry_require_independent_decisions(client, seed, duty, employee):
    url, supervisor, key = duty
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="times@primary.example.com", roles=["hr_admin"])
    foreign = secondary_headers(
        client,
        seed,
        email="times@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    history = url + "/time-corrections"
    data = proposal(client, url, supervisor)
    assert (
        client.post(history, headers=supervisor, json={**data, "evidence": "    "}).status_code
        == 422
    )
    assert client.post(history, headers=employee["headers"], json=data).status_code == 403
    assert client.post(history, headers=foreign, json=data).status_code == 404
    created = client.post(history, headers=supervisor, json=data)
    assert created.status_code == 201, created.text
    assert client.post(history, headers=supervisor, json=data).status_code == 409
    item = client.get(QUEUE, headers=admin).json()["items"][0]
    assert not item["requires_hr"] and item["can_decide"]
    assert client.get(QUEUE, headers=foreign).json()["total"] == 0
    path = f"{QUEUE}/{item['id']}/review"
    approve = {"decision": "approve", "review_version": item["review_version"]}
    assert client.post(path, headers=supervisor, json=approve).status_code == 403
    assert (
        client.post(
            f"{BASE}/checkout-corrections/{item['id']}/review", headers=admin, json=approve
        ).status_code
        == 404
    )
    clarify = {**approve, "decision": "clarify", "comments": "Lampirkan nomor piket"}
    assert client.post(path, headers=hr, json=clarify).status_code == 200
    assert client.post(path, headers=hr, json=approve).status_code == 409
    item = client.get(QUEUE, headers=hr).json()["items"][0]
    assert item["clarification"] == clarify["comments"]
    approve["review_version"] = item["review_version"]
    ready = Barrier(2)

    def decide(headers):
        ready.wait(timeout=5)
        return client.post(path, headers=headers, json=approve).status_code

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(decide, [admin, hr])) == [200, 409]
    assert client.get(url, headers=hr).json()["actual_work_minutes"] == 480
    assert client.post(history, headers=supervisor, json=data).status_code == 409
    changed = (START + timedelta(minutes=20)).isoformat()
    data = proposal(client, url, admin, actual_check_in=changed)
    response = client.post(history, headers=admin, json=data)
    assert response.status_code == 201, response.text
    item = client.get(QUEUE, headers=supervisor).json()["items"][0]
    assert item["requires_hr"] and not item["can_decide"]
    path = f"{QUEUE}/{item['id']}/review"
    approve["review_version"] = item["review_version"]
    assert client.post(path, headers=supervisor, json=approve).status_code == 403
    assert client.post(path, headers=admin, json=approve).status_code == 403
    response = client.post(path, headers=hr, json=approve)
    assert response.status_code == 200, response.text
    assert client.get(QUEUE, headers=hr).json()["total"] == 0
    first, second = reversed(client.get(history, headers=hr).json())
    assert first["original_check_out"] is None
    assert second["impact"]["actual_work_minutes"] == 460
    assert first["roster_assignment_id"] == second["roster_assignment_id"]
    assert second["attendance_date"] == START.date().isoformat()

    async def verify():
        async with AsyncSession(engine) as db:
            saved = await db.get(AttendanceRecord, key)
            assert saved.occurred_at == START and saved.actual_check_in.isoformat() == changed
            rows = (
                await db.scalars(
                    select(AttendanceCorrectionRequest).where(
                        AttendanceCorrectionRequest.attendance_record_id == key
                    )
                )
            ).all()
            assert len(rows) == 2
            for request in rows:
                assert datetime.fromisoformat(request.before_snapshot["actual_check_in"]) == START
                assert (
                    request.reviewed_at
                    and str(request.reviewed_by) != request.before_snapshot["submitted_by"]
                )

    asyncio.run(verify())


@pytest.mark.parametrize("before_capture", [False, True])
def test_high_risk_and_clarification_invalidate_review(client, seed, duty, before_capture):
    url, supervisor, key = duty
    admin = auth_headers(client)

    async def flag():
        async with AsyncSession(engine) as db, db.begin():
            row = await db.get(AttendanceRecord, key)
            row.approval_status = "pending"
            row.check_in_status = row.attendance_status = "pending_review"
            db.add(
                AttendanceException(
                    organization_id=seed["org"].id,
                    employee_id=row.employee_id,
                    attendance_record_id=None if before_capture else key,
                    code="mock_location_signal" if before_capture else "mock_location",
                    details={
                        "office_id": str(row.office_id),
                        "duty": str(row.roster_assignment_id),
                    },
                )
            )

    asyncio.run(flag())

    def pending(headers):
        return client.get(
            BASE + "/approvals/pending", params={"record_id": str(key)}, headers=headers
        ).json()["items"][0]

    row = pending(supervisor)
    assert row["requires_hr"] and not row["can_decide"]
    decision = {"decision": "approve", "review_version": row["review_version"]}
    assert client.post(url + "/review", headers=supervisor, json=decision).status_code == 403
    clarify = {"comments": "Periksa catatan piket", "review_version": row["review_version"]}
    assert client.post(url + "/clarification", headers=supervisor, json=clarify).status_code == 200
    assert client.post(url + "/review", headers=admin, json=decision).status_code == 409
    updated = pending(admin)
    assert updated["can_decide"] and updated["clarification"] == clarify["comments"]
    decision["review_version"] = updated["review_version"]
    assert client.post(url + "/review", headers=admin, json=decision).status_code == 200


def test_locked_period_blocks_pending_correction(client, duty, employee):
    url, supervisor, _ = duty
    admin = auth_headers(client)
    result = client.post(
        url + "/time-corrections", headers=supervisor, json=proposal(client, url, supervisor)
    )
    assert result.status_code == 201
    item = client.get(QUEUE, headers=admin).json()["items"][0]

    async def lock():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                ReportEdition(
                    office_id=UUID(employee["office_id"]),
                    start=START.date(),
                    end=START.date(),
                    payroll=True,
                    revision=1,
                    state="locked",
                    snapshot={},
                    history=[],
                )
            )

    asyncio.run(lock())
    response = client.post(
        f"{QUEUE}/{item['id']}/review",
        headers=admin,
        json={"decision": "approve", "review_version": item["review_version"]},
    )
    assert response.status_code == 409
    assert client.get(url, headers=admin).json()["actual_check_out"] is None
