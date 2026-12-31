import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.schemas import VersionRules
from app.attendance.services import attendance_engine, session_service
from app.attendance.services.attendance_engine import _check_location_evidence, _time_gate
from app.attendance.services.calculator import calculate
from app.core.exceptions import ValidationError
from app.models.entities import (
    AttendancePolicyVersion, AttendanceRecord, BkoAssignment, Employee, Office, Position, RosterAssignment,
    RosterPost, Shift,
)
from app.services import attendance_evidence_service as evidence
from tests.biometric_fixtures import make_frame
from tests.conftest import engine
from tests.test_attendance_units import _window


def rules(**overrides):
    return dict(VersionRules(**overrides).model_dump(), policy_versions=["v1"])


def test_thresholds_and_daily_cap():
    window = _window()
    start, end = window.scheduled_start, window.scheduled_end
    policy = rules(overtime_enabled=True)

    def result(delay, extra, previous=0):
        return calculate(window, check_in=start + timedelta(minutes=delay),
                         check_out=end + timedelta(minutes=extra), policy=policy,
                         prior_work_minutes=previous)

    assert result(10, 0).late_minutes == 0
    assert result(15, 0).late_minutes == 15
    assert result(0, -5).early_departure_minutes == 5
    assert result(0, 29).overtime_minutes == 0
    assert result(0, 30).overtime_minutes == 30
    assert result(0, 45).overtime_minutes == 45
    assert result(0, 45, 240).overtime_minutes == 0
    assert calculate(window, check_in=start, check_out=end + timedelta(minutes=45),
                     breaks=[(end, end + timedelta(minutes=20))], policy=policy).overtime_minutes == 0
    policy["overtime_minimum_minutes"] = 60
    assert result(0, 45).overtime_minutes == 0
    policy["shift_grace_minutes"] = 0
    assert result(1, 0).late_minutes == 1


def test_time_window_inclusive_and_exception_reason():
    w = _window()
    for event, anchor, delta in (
        ("check_in", w.scheduled_start, -60),
        ("check_in", w.scheduled_start, 120),
        ("check_out", w.scheduled_end, 120),
    ):
        limit = anchor + timedelta(minutes=delta)
        assert _time_gate(w, event, limit, rules(), None) == []
        beyond = limit + timedelta(seconds=1 if delta > 0 else -1)
        with pytest.raises(ValidationError):
            _time_gate(w, event, beyond, rules(), None)
        assert _time_gate(w, event, beyond, rules(), "Penugasan") == ["outside_attendance_window"]


@pytest.mark.parametrize("age,mock", [(31, False), (-1, False), (0, True), (0, None)])
def test_gps_freshness_and_mock_signal(age, mock):
    now = datetime.now(timezone.utc)
    capture = SimpleNamespace(gps_captured_at=now - timedelta(seconds=age), is_mock_location=mock)
    with pytest.raises(ValidationError):
        _check_location_evidence(capture, rules(), now)


def test_overnight_assignment_uses_frozen_position_rules(client, seed, employee, monkeypatch):
    org = seed["org"].id
    employee_id = UUID(employee["employee_id"])
    start = datetime(2026, 5, 1, 15, tzinfo=timezone.utc)  # 22:00 Jakarta
    now = start + timedelta(minutes=15)
    monkeypatch.setattr(session_service, "utcnow", lambda: now)
    monkeypatch.setattr(attendance_engine, "utcnow", lambda: now)
    monkeypatch.setattr(attendance_engine, "get_settings", lambda: SimpleNamespace(attendance_evidence_enabled=True))
    monkeypatch.setattr(evidence, "get_settings", lambda: SimpleNamespace(
        attendance_evidence_enabled=True, attendance_evidence_retention_days=30
    ))
    monkeypatch.setattr(evidence, "get_active_target", AsyncMock(return_value=SimpleNamespace(profile_id=None)))
    store_evidence = Mock(return_value="local")
    monkeypatch.setattr(evidence, "_put_storage", store_evidence)

    async def arrange():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            office = Office(organization_id=org, name="Temporary", code="TMP", latitude=-6.2,
                            longitude=106.8, geofence_override_enabled=True, geofence_radius=1)
            position = Position(organization_id=org, name="Officer", code="SEC")
            db.add(office)
            await db.flush()
            shift = Shift(office_id=office.id, organization_id=org, name="Night", code="NIGHT", start_time=start.time(),
                          end_time=(start + timedelta(hours=8)).time(), inherit_grace=False)
            db.add_all([office, position, shift])
            await db.flush()
            person = await db.get(Employee, employee_id)
            person.position_id = position.id
            post = RosterPost(organization_id=org, office_id=office.id, name="Post", code="P")
            db.add(post)
            await db.flush()
            bko = BkoAssignment(
                organization_id=org, replacement_employee_id=employee_id, office_id=office.id,
                post_id=post.id, shift_id=shift.id, duty_date=start.date(), planned_start=start,
                planned_end=start + timedelta(hours=8), reason="Test", created_by=seed["admin"].id,
                idempotency_key=str(uuid4()),
            )
            db.add(bko)
            await db.flush()
            duty = RosterAssignment(
                organization_id=org, employee_id=employee_id, office_id=office.id,
                post_id=post.id, shift_id=shift.id, duty_date=start.date(), planned_start=start,
                planned_end=start + timedelta(hours=8), source="bko", bko_assignment_id=bko.id,
            )
            db.add(duty)
            for code, site, job, overrides, approval in (
                ("ORG", None, None, VersionRules(biometric_required=False, liveness_required=False,
                                                grace_period_minutes=30).model_dump(), "approved"),
                ("SITE", office.id, None, {"geofence_radius_meters": 200}, "approved"),
                ("JOB", office.id, position.id, {"overtime_enabled": True}, "approved"),
                ("PENDING", office.id, position.id, {"geofence_radius_meters": 1}, "pending"),
            ):
                db.add(AttendancePolicyVersion(
                    organization_id=org, series_id=uuid4(), name=code, code=code, version=1,
                    status="active", approval_status=approval, office_id=site, position_id=job,
                    rules=overrides, reason="Fixture", effective_from=start.date(),
                    effective_until=start.date() if site else None,
                ))
            await db.commit()
            return office.id, duty.id

    office_id, assignment_id = asyncio.run(arrange())

    def session(event):
        result = client.post("/api/v1/attendance/sessions", headers=employee["headers"],
                             json={"event_type": event, "office_id": str(office_id)})
        assert result.status_code == 201, result.text
        policy = result.json()["policy"]
        assert policy["office"] == "Temporary" and policy["assignment_id"] == str(assignment_id)
        assert policy["radius_meters"] == 200 and policy["grace_minutes"] == 0
        assert policy["name"] == "JOB" and policy["workday"] == start.date().isoformat()
        assert policy["allow_offline"] is False and result.json()["requires_selfie"]
        assert datetime.fromisoformat(policy["end"]) == start + timedelta(hours=8)
        assert policy["start"].endswith("22:00:00+07:00")
        assert datetime.fromisoformat(policy["earliest_entry"]) == start - timedelta(minutes=60)
        assert datetime.fromisoformat(policy["latest_entry"]) == start + timedelta(minutes=120)
        assert datetime.fromisoformat(policy["latest_exit"]) == start + timedelta(hours=10)
        return dict(session_id=result.json()["id"], session_token=result.json()["session_token"],
                    latitude=-6.2005, longitude=106.8, gps_accuracy_meters=10, is_mock_location=False,
                    gps_captured_at=now.isoformat(), device_timestamp=now.isoformat(),
                    idempotency_key=str(uuid4()), selfie_frame=make_frame(40))

    def submit(path, data):
        return client.post("/api/v1/attendance/" + path, headers=employee["headers"], json=data)

    async def set_bko_status(status):
        async with AsyncSession(engine) as db:
            duty = await db.get(RosterAssignment, assignment_id)
            bko = await db.get(BkoAssignment, duty.bko_assignment_id)
            bko.status = status
            await db.commit()

    asyncio.run(set_bko_status("cancelled"))
    denied = client.post("/api/v1/attendance/sessions", headers=employee["headers"],
                         json={"event_type": "check_in", "office_id": str(office_id)})
    assert denied.status_code == 403
    asyncio.run(set_bko_status("active"))
    payload = session("check_in")
    assert submit("check-in", {**payload, "is_mock_location": True}).status_code == 422
    assert submit("check-in", {**payload, "selfie_frame": None}).status_code == 422
    invalid = submit("check-in", {**payload, "selfie_frame": "broken"})
    assert invalid.status_code == 422 and invalid.json()["code"] == "attendance_invalid_selfie"
    response = submit("check-in", payload)
    assert response.status_code == 200, response.text
    assert response.json()["late_minutes"] == 15
    assert response.json()["attendance_status"] == "late"
    async def change_plan():
        async with AsyncSession(engine) as db:
            duty = await db.get(RosterAssignment, assignment_id)
            duty.planned_end += timedelta(hours=1)
            await db.commit()

    asyncio.run(change_plan())
    now = start + timedelta(hours=8, minutes=45)
    response = submit("check-out", session("check_out"))
    assert response.status_code == 200, response.text
    assert response.json()["overtime_minutes"] == 45
    assert store_evidence.call_count == 2

    async def verify():
        async with AsyncSession(engine) as db:
            record = await db.scalar(select(AttendanceRecord).where(
                AttendanceRecord.roster_assignment_id == assignment_id
            ))
            assert record.attendance_date == start.date()
            assert record.policy_snapshot["shift_grace_minutes"] == 0
            assert record.policy_snapshot["rule_sources"]["overtime_enabled"]["scope"] == "position"
            assert record.policy_snapshot["geofence_radius_meters"] == 200

    asyncio.run(verify())


async def add_policy_duty(db, org, person):
    """Exercise scheduled policy gates independently of the unscheduled check-in ban."""
    start = datetime.now(timezone.utc) - timedelta(minutes=1)
    site = UUID(person["office_id"])
    post = RosterPost(organization_id=org, office_id=site, name="Policy post", code="POL")
    db.add(post)
    await db.flush()
    db.add(RosterAssignment(
        organization_id=org, office_id=site, post_id=post.id,
        employee_id=UUID(person["employee_id"]),
        duty_date=start.astimezone(ZoneInfo("Asia/Jakarta")).date(),
        planned_start=start, planned_end=start + timedelta(hours=8),
    ))


def test_biometric_policy_rejects_unavailable_service_and_stale_session(
    client, seed, enrolled_employee, monkeypatch
):
    from app.core.config import get_settings

    org = seed["org"].id
    headers = enrolled_employee["headers"]
    url = "/api/v1/attendance/sessions"
    version_id = uuid4()

    async def activate():
        async with AsyncSession(engine) as db:
            await add_policy_duty(db, org, enrolled_employee)
            db.add(AttendancePolicyVersion(
                id=version_id, organization_id=org, series_id=uuid4(), name="Face", code="FACE",
                version=1, status="active", approval_status="approved", reason="Test",
                effective_from=datetime.now(timezone.utc).date() - timedelta(days=1),
                rules=VersionRules().model_dump(),
            ))
            await db.commit()

    asyncio.run(activate())
    settings = get_settings()
    monkeypatch.setattr(settings, "biometric_enabled", False)
    blocked = client.post(url, headers=headers, json={"event_type": "check_in"})
    assert blocked.status_code == 422 and blocked.json()["code"] == "biometric_unavailable"
    monkeypatch.setattr(settings, "biometric_enabled", True)
    issued = client.post(url, headers=headers, json={"event_type": "check_in"})
    assert issued.status_code == 201, issued.text
    session = issued.json()
    assert session["requires_gps_capture"] and not session["requires_selfie"]
    assert session["challenge_type"] and session["verification_session_token"]

    async def expire():
        async with AsyncSession(engine) as db:
            version = await db.get(AttendancePolicyVersion, version_id)
            version.status = "archived"
            await db.commit()

    asyncio.run(expire())
    result = client.post("/api/v1/attendance/check-in", headers=headers, json={
        "session_id": session["id"], "session_token": session["session_token"],
        "latitude": -6.2, "longitude": 106.8, "gps_accuracy_meters": 10,
        "device_timestamp": datetime.now(timezone.utc).isoformat(), "idempotency_key": str(uuid4()),
    })
    assert result.status_code == 409 and "Buat sesi baru" in result.text


def test_shift_grace_can_switch_between_inherited_and_zero(client, seed):
    from tests.conftest import auth_headers

    headers = auth_headers(client)
    from tests.test_shifts_api import _create_office
    office_id = _create_office(client, headers, seed["org"].id)["id"]
    url = "/api/v1/admin/shifts"
    created = client.post(url, headers=headers, json={
        "office_id": office_id, "name": "Day", "code": "TEST", "start_time": "08:00", "end_time": "16:00",
    }).json()
    assert created["inherit_grace"] is True
    path = f"{url}/{created['id']}"
    explicit = client.patch(path, headers=headers, json={"grace_period_minutes": 0})
    assert explicit.json()["inherit_grace"] is False
    inherited = client.patch(path, headers=headers, json={"inherit_grace": True})
    assert inherited.json()["inherit_grace"] is True


def test_offline_window_limited_by_approved_policy(client, seed, employee, monkeypatch):
    from app.attendance.services import sync_service

    now = datetime.now(timezone.utc)
    org = seed["org"].id

    async def add_base():
        async with AsyncSession(engine) as db:
            await add_policy_duty(db, org, employee)
            db.add(AttendancePolicyVersion(
                organization_id=org, series_id=uuid4(), name="Offline", code="OFF", version=1,
                status="active", approval_status="approved", reason="Test",
                effective_from=now.date() - timedelta(days=1),
                rules=VersionRules(biometric_required=False, liveness_required=False,
                                   allow_offline_submission=True, offline_window_minutes=5).model_dump(),
            ))
            await db.commit()

    asyncio.run(add_base())
    headers = employee["headers"]
    issued = client.post("/api/v1/attendance/sessions", headers=headers, json={"event_type": "check_in"})
    assert issued.status_code == 201, issued.text
    session = issued.json()
    monkeypatch.setattr(sync_service, "utcnow", lambda: now + timedelta(minutes=6))
    item = {
        "session_id": session["id"], "session_token": session["session_token"],
        "event_type": "check_in", "client_event_id": str(uuid4()), "idempotency_key": str(uuid4()),
        "latitude": -6.2, "longitude": 106.8, "gps_accuracy_meters": 10, "device_timestamp": now.isoformat(),
    }
    response = client.post("/api/v1/attendance/sync/batches", headers=headers,
                           json={"batch_id": str(uuid4()), "items": [item]})
    assert response.status_code == 200, response.text
    assert response.json()["results"][0]["rejection_reason"] == "stale_offline_event"

    monkeypatch.setattr(attendance_engine, "get_settings", lambda: SimpleNamespace(attendance_evidence_enabled=True))
    monkeypatch.setattr(evidence, "get_settings", lambda: SimpleNamespace(
        attendance_evidence_enabled=True, attendance_evidence_retention_days=30
    ))
    monkeypatch.setattr(evidence, "get_active_target", AsyncMock(return_value=SimpleNamespace(profile_id=None)))
    monkeypatch.setattr(evidence, "_put_storage", Mock(return_value="local"))
    issued = client.post("/api/v1/attendance/sessions", headers=headers, json={"event_type": "check_in"})
    assert issued.status_code == 201, issued.text
    session = issued.json()
    assert session["policy"]["allow_offline"] and session["policy"]["offline_minutes"] == 5
    captured = datetime.now(timezone.utc)
    monkeypatch.setattr(sync_service, "utcnow", lambda: captured + timedelta(seconds=3))
    item.update(session_id=session["id"], session_token=session["session_token"], client_event_id=str(uuid4()),
                idempotency_key=str(uuid4()), device_timestamp=captured.isoformat(), gps_captured_at=captured.isoformat(),
                is_mock_location=False, selfie_frame=make_frame(40), time_exception_reason="Penugasan tambahan",
                outside_geofence_reason="Lokasi penugasan tambahan")
    synced = client.post("/api/v1/attendance/sync/batches", headers=headers,
                         json={"batch_id": str(uuid4()), "items": [item]})
    assert synced.json()["results"][0]["status"] == "pending_review", synced.text


def test_approved_nonbiometric_path_still_checks_gps(client, seed, employee, monkeypatch, tmp_path):
    from app.biometrics.services.pipeline import get_face_pipeline
    from app.core.config import get_settings

    client.app.dependency_overrides.pop(get_face_pipeline, None)
    monkeypatch.setattr(get_settings(), "biometric_enabled", False)
    monkeypatch.setattr(get_settings(), "attendance_evidence_enabled", True)
    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(get_settings(), "attendance_evidence_storage_backend", "local")
    now = datetime.now(timezone.utc)

    async def approve_alternative():
        async with AsyncSession(engine) as db:
            await add_policy_duty(db, seed["org"].id, employee)
            db.add(AttendancePolicyVersion(
                organization_id=seed["org"].id, series_id=uuid4(), name="GPS", code="GPS", version=1,
                status="active", approval_status="approved", reason="Synthetic alternative",
                effective_from=now.date() - timedelta(days=1),
                rules=VersionRules(biometric_required=False, liveness_required=False).model_dump(),
            ))
            await db.commit()

    asyncio.run(approve_alternative())
    headers = employee["headers"]
    base = "/api/v1/attendance/"
    session = client.post(base + "sessions", headers=headers, json={"event_type": "check_in"})
    assert session.status_code == 201
    body = session.json()
    assert body["requires_gps_capture"] and not body.get("verification_session_token")
    assert body["requires_selfie"] and not body.get("challenge_type")
    captured = datetime.now(timezone.utc).isoformat()
    data = {
        "session_id": body["id"], "session_token": body["session_token"], "idempotency_key": str(uuid4()),
        "latitude": -6.2, "longitude": 106.8, "gps_accuracy_meters": 10,
        "is_mock_location": False, "gps_captured_at": captured, "device_timestamp": captured,
    }
    data["time_exception_reason"] = "Penugasan tambahan"
    rejected = client.post(base + "check-in", headers=headers, json={**data, "is_mock_location": True})
    assert rejected.status_code == 422 and rejected.json()["code"] == "attendance_location_retry"
    missing = client.post(base + "check-in", headers=headers, json=data)
    assert missing.status_code == 422 and missing.json()["code"] == "attendance_selfie_required"
    data.update(selfie_frame=make_frame(40))
    accepted = client.post(base + "check-in", headers=headers, json=data)
    assert accepted.status_code == 200 and accepted.json()["attendance_id"], accepted.json().get("code")
