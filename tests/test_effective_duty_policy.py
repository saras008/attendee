"""Ticket 29: live time extensions, immutable shift rules and approved leave."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import emergency_policy_api
from app.attendance.schemas import VersionRules
from app.attendance.services import attendance_engine, session_service
from app.attendance.services.policy import decision_policy
from app.core.config import get_settings
from app.models.entities import (
    AttendanceAuditLog,
    AttendanceEvent,
    AttendancePolicyVersion,
    AttendanceRecord,
    Employee,
    Office,
    PolicyNotice,
    RosterAssignment,
    RosterPost,
)
from tests.biometric_fixtures import make_frame
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_dashboard_summary_round1 import JAKARTA, URL, _add_leave

RULES = "/api/v1/admin/attendance-emergency-policies"
BASE = "/api/v1/attendance/"
START = datetime(2026, 5, 4, 15, tzinfo=UTC)  # 22:00 Jakarta
END = START + timedelta(hours=8)


async def arrange(org, employee, start=START):
    async with AsyncSession(engine) as db, db.begin():
        site = UUID(employee["office_id"])
        post = RosterPost(organization_id=org, office_id=site, name="Gate", code="G")
        db.add(post)
        await db.flush()
        duty = RosterAssignment(
            organization_id=org,
            employee_id=UUID(employee["employee_id"]),
            office_id=site,
            post_id=post.id,
            duty_date=start.astimezone(JAKARTA).date(),
            planned_start=start,
            planned_end=start + timedelta(hours=8),
        )
        version = AttendancePolicyVersion(
            organization_id=org,
            series_id=uuid4(),
            name="Base",
            code="BASE",
            version=1,
            status="active",
            approval_status="approved",
            reason="Synthetic baseline",
            effective_from=duty.duty_date,
            rules=VersionRules(
                biometric_required=False,
                liveness_required=False,
                grace_period_minutes=10,
                geofence_radius_meters=125,
                allowed_late_checkout_minutes=15,
            ).model_dump(),
        )
        db.add_all([duty, version])
        await db.flush()
        return duty.id, version.id


def proposal(employee):
    return {
        "office_id": employee["office_id"],
        "starts_at": (END - timedelta(hours=1)).isoformat(),
        "ends_at": (END + timedelta(hours=2)).isoformat(),
        "extra_minutes": 60,
        "reason": "Synthetic disruption",
        "evidence": "Synthetic support reference",
    }


def test_emergency_policy_scope_and_approval(client, seed, employee, monkeypatch):
    monkeypatch.setattr(emergency_policy_api, "utcnow", lambda: START)
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="review@primary.example.com", roles=["hr_admin"])
    other = secondary_headers(
        client,
        seed,
        email="foreign@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    payload = proposal(employee)
    assert client.post(RULES, headers=employee["headers"], json=payload).status_code == 403
    assert client.post(RULES, headers=other, json=payload).status_code == 422
    for change in (
        {"ends_at": (END + timedelta(days=1)).isoformat()},
        {"reason": " " * 20},
        {"evidence": ""},
        {"geofence_required": False},
        {"biometric_required": False},
    ):
        assert client.post(RULES, headers=admin, json={**payload, **change}).status_code == 422
    rule = client.post(RULES, headers=admin, json=payload)
    assert rule.status_code == 201, rule.text
    path = f"{RULES}/{rule.json()['id']}/decision"
    approve = {"decision": "approve"}
    assert client.post(path, headers=admin, json=approve).status_code == 403
    assert client.post(path, headers=other, json=approve).status_code == 404
    ready = Barrier(2)

    def decide(headers):
        ready.wait(timeout=5)
        return client.post(path, headers=headers, json=approve).status_code

    second_hr = secondary_headers(
        client, seed, email="second@primary.example.com", roles=["hr_admin"]
    )
    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(decide, [hr, second_hr])) == [200, 409]
    next_id = client.post(RULES, headers=admin, json=payload).json()["id"]
    next_path = f"{RULES}/{next_id}/decision"
    assert client.post(next_path, headers=hr, json=approve).status_code == 409
    assert (
        client.post(next_path, headers=hr, json={"decision": "reject"}).json()["status"]
        == "rejected"
    )
    rows = client.get(RULES, params={"office_id": employee["office_id"]}, headers=hr).json()
    assert {row["status"] for row in rows} == {"approved", "rejected"}


def test_overnight_extension_changes_only_checkout_window(
    client, seed, employee, monkeypatch, tmp_path
):
    org = seed["org"].id
    duty_id, original = asyncio.run(arrange(org, employee))
    now = START + timedelta(minutes=5)
    for module in (attendance_engine, session_service, emergency_policy_api):
        monkeypatch.setattr(module, "utcnow", lambda: now)
    monkeypatch.setattr(get_settings(), "attendance_evidence_enabled", True)
    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(get_settings(), "attendance_evidence_storage_backend", "local")

    def session(event):
        response = client.post(
            BASE + "sessions", json={"event_type": event}, headers=employee["headers"]
        )
        assert response.status_code == 201, response.text
        data = response.json()
        policy = data["policy"]
        assert policy["radius_meters"] == 125 and policy["grace_minutes"] == 10
        assert policy["workday"] == START.date().isoformat() and policy["assignment_id"] == str(
            duty_id
        )
        return data

    def submit(path, data):
        payload = {
            "session_id": data["id"],
            "session_token": data["session_token"],
            "idempotency_key": str(uuid4()),
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 10,
            "is_mock_location": False,
            "gps_captured_at": now.isoformat(),
            "device_timestamp": now.isoformat(),
            "selfie_frame": make_frame(40),
        }
        response = client.post(BASE + path, headers=employee["headers"], json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["attendance_status"] == "present"
        assert client.post(BASE + path, headers=employee["headers"], json=payload).json()[
            "duplicate"
        ]
        return UUID(response.json()["attendance_id"])

    record_id = submit("check-in", session("check_in"))

    async def change_policy():
        async with AsyncSession(engine) as db, db.begin():
            record = await db.get(AttendanceRecord, record_id)
            db.add(
                AttendancePolicyVersion(
                    organization_id=org,
                    office_id=record.office_id,
                    series_id=uuid4(),
                    name="New",
                    code="NEW",
                    version=1,
                    status="active",
                    approval_status="approved",
                    reason="Synthetic replacement",
                    effective_from=START.date(),
                    rules={
                        "grace_period_minutes": 0,
                        "geofence_radius_meters": 5,
                        "allowed_late_checkout_minutes": 0,
                    },
                )
            )
            return record.policy_snapshot

    now = START + timedelta(hours=4)
    before = asyncio.run(change_policy())
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="review@primary.example.com", roles=["hr_admin"])
    rule_id = client.post(RULES, headers=admin, json=proposal(employee)).json()["id"]
    assert (
        client.post(
            f"{RULES}/{rule_id}/decision", headers=hr, json={"decision": "approve"}
        ).status_code
        == 200
    )
    assert datetime.fromisoformat(session("check_out")["policy"]["latest_exit"]) == END + timedelta(
        minutes=15
    )
    now = END + timedelta(minutes=45)
    checkout = session("check_out")
    assert datetime.fromisoformat(checkout["policy"]["latest_exit"]) == END + timedelta(minutes=75)
    assert submit("check-out", checkout) == record_id

    async def verify():
        async with AsyncSession(engine) as db:
            record = await db.get(AttendanceRecord, record_id)
            assert record.policy_snapshot == before
            assert record.actual_check_out == now and record.attendance_date == START.date()
            events = (
                await db.scalars(
                    select(AttendanceEvent)
                    .where(AttendanceEvent.attendance_record_id == record_id)
                    .order_by(AttendanceEvent.event_timestamp)
                )
            ).all()
            assert len(events) == 2
            assert events[0].metadata_json["policy_snapshot"] == before
            assert events[1].metadata_json["policy_snapshot"]["emergency_window"]["id"] == rule_id
            audit = await db.scalar(
                select(AttendanceAuditLog).where(
                    AttendanceAuditLog.attendance_record_id == record_id,
                    AttendanceAuditLog.action == "attendance.check_out",
                )
            )
            assert audit.metadata_json["emergency_policy_id"] == rule_id
            assert audit.metadata_json["policy_versions"] == [str(original)]
            person = await db.get(Employee, record.employee_id)
            assert await db.scalar(
                select(PolicyNotice.id).where(
                    PolicyNotice.user_id == person.user_id,
                    PolicyNotice.event == f"{rule_id}:approved",
                )
            )
            office = await db.get(Office, record.office_id)
            for at, active in ((END - timedelta(hours=1), True), (END + timedelta(hours=2), False)):
                snapshot = await decision_policy(
                    db, person, office, START.date(), at, record=record
                )
                assert ("emergency_window" in snapshot.values) is active
                assert snapshot.values["allowed_late_checkout_minutes"] == 15

    asyncio.run(verify())


def test_approved_leave_is_not_absent_on_overnight_duty(client, seed, employee):
    day = datetime.now(JAKARTA).date() - timedelta(days=3)
    asyncio.run(arrange(seed["org"].id, employee, datetime.combine(day, START.time(), UTC)))
    asyncio.run(_add_leave(seed["org"].id, employee["employee_id"], day))
    result = client.get(
        URL,
        headers=auth_headers(client),
        params={"office_id": employee["office_id"], "target_date": day.isoformat()},
    )
    assert result.status_code == 200, result.text
    final = result.json()["final_day"]
    assert final["scheduled"] == final["on_leave"] == 1
    assert final["absent"] == 0
