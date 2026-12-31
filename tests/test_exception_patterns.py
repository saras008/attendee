import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import exception_patterns
from app.models.entities import AttendanceException, AttendanceRecord
from tests.conftest import OFFICE_FIXTURE_PAYLOAD, auth_headers, engine, secondary_headers
from tests.test_dashboard_summary_round1 import _assignment, _place, _post
from tests.test_phase6_api import _create_employee, _create_office

URL = "/api/v1/attendance/exception-patterns"


def test_shared_gps_is_technical_without_discipline_or_duplicate_counts(
    client, seed, employee, monkeypatch
):
    org = seed["org"].id
    admin = auth_headers(client)
    site = {"id": employee["office_id"]}
    people = [UUID(employee["employee_id"])]
    for _ in range(2):
        person = _create_employee(client, admin, org)
        _place(client, admin, org, person, site)
        people.append(UUID(person["id"]))
    other = _create_office(client, admin, org)
    day = datetime(2031, 5, 1, 9, tzinfo=UTC)

    async def arrange():
        async with AsyncSession(engine) as db, db.begin():
            for index, person in enumerate([*people, people[0], people[1]]):
                at = day + timedelta(days=int(index >= 3))
                record = AttendanceRecord(
                    organization_id=org,
                    employee_id=person,
                    office_id=UUID((other if index == 4 else site)["id"]),
                    attendance_type="check_in",
                    occurred_at=at,
                    attendance_date=at.date(),
                    status="rejected" if index == 0 else "active",
                    attendance_status="rejected" if index == 0 else "pending_review",
                    actual_check_in=at if index == 0 else None,
                    scheduled_check_out=at if index == 0 else None,
                    service_line_at_entry="security",
                    idempotency_key=uuid4().hex,
                )
                db.add(record)
                await db.flush()
                codes = ["poor_gps_accuracy", "gps_accuracy_exceeded"]
                if index == 0:
                    codes.extend(["failed_liveness", "invalid_gps_evidence", "outside_geofence"])
                if index < 4:
                    codes.append(
                        (
                            "mock_location",
                            "identity_conflict",
                            "evidence_conflict",
                            "suspected_manipulation",
                        )[index]
                    )
                for code in codes:
                    db.add(
                        AttendanceException(
                            organization_id=org,
                            employee_id=person,
                            attendance_record_id=record.id,
                            code=code,
                            details={"private": "sensitive"},
                        )
                    )

    asyncio.run(arrange())

    def query(headers=admin, **params):
        return client.get(
            URL,
            headers=headers,
            params={"date_from": "2031-05-01", "date_to": "2031-05-02", **params},
        )

    monkeypatch.setattr(exception_patterns, "_now", lambda: day + timedelta(days=7))
    response = query(person_threshold=2, service_line="security")
    assert response.status_code == 200, response.text
    assert "sensitive" not in response.text and all(str(p) not in response.text for p in people)
    rows = response.json()["items"]
    assert not any(r["category"] == "missing_out" for r in rows)
    gps = rows[0]
    assert gps["category"] == "gps" and gps["urgency"] == "technical"
    assert gps["occurrences"] == 4 and gps["affected_people"] == 3
    assert gps["repeated_people"] == 1 and gps["site_pattern"]
    assert "jaringan" in gps["reason"]
    assert {r["category"] for r in rows if r["risk"] == "high"} == {"identity", "evidence"}
    assert next(r for r in rows if r["category"] == "evidence")["occurrences"] == 4
    assert next(r for r in rows if r["category"] == "radius")["risk"] == "medium"
    assert not next(r for r in rows if r["office_id"] == other["id"])["site_pattern"]
    filtered = query(site_threshold=4, office_id=site["id"]).json()["items"]
    assert all(not r["site_pattern"] and not r["repeated_people"] for r in filtered)
    assert query(service_line="driver").json()["items"] == []
    for params in (
        {"person_threshold": 1},
        {"site_threshold": 101},
        {"date_to": "2031-06-01"},
        {"date_to": "2031-04-30"},
    ):
        assert query(**params).status_code == 422
    assert query(employee["headers"]).status_code == 403
    foreign = secondary_headers(
        client,
        seed,
        email="foreign31@other.example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    assert query(foreign).json()["items"] == []
    assert query(foreign, office_id=site["id"]).status_code == 403
    local = secondary_headers(
        client,
        seed,
        email="office31@primary.example.com",
        roles=["office_admin"],
        office_id=site["id"],
    )
    assert query(local, office_id=other["id"]).status_code == 403
    assert {r["office_id"] for r in query(local).json()["items"]} == {site["id"]}

    async def verify():
        async with AsyncSession(engine) as db:
            assert set(await db.scalars(select(AttendanceRecord.attendance_status))) == {
                "pending_review",
                "rejected",
            }
            assert set(await db.scalars(select(AttendanceException.status))) == {"open"}

    asyncio.run(verify())


def test_overnight_missing_times_follow_local_duty_and_frozen_deadline(client, seed, monkeypatch):
    headers = auth_headers(client)
    org = seed["org"].id
    office = client.post(
        f"/api/v1/offices?organization_id={org}",
        headers=headers,
        json={**OFFICE_FIXTURE_PAYLOAD, "timezone": "Asia/Jayapura"},
    ).json()
    person = _create_employee(client, headers, org)
    _place(client, headers, org, person, office)
    start = datetime(2031, 12, 31, 23, tzinfo=ZoneInfo("Asia/Jayapura"))
    end = start + timedelta(hours=7)
    duty = _assignment(
        client,
        headers,
        org,
        office,
        _post(client, headers, office),
        person,
        start,
        end,
        start.date(),
    )
    now = start + timedelta(hours=1)
    monkeypatch.setattr(exception_patterns, "_now", lambda: now)

    def categories(day="2031-12-31"):
        response = client.get(URL, headers=headers, params={"date_from": day, "date_to": day})
        assert response.status_code == 200, response.text
        return {row["category"] for row in response.json()["items"]}

    assert categories() == {"missing_in"}
    assert categories("2032-01-01") == set()

    async def check_in():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                AttendanceRecord(
                    organization_id=org,
                    employee_id=UUID(person["id"]),
                    office_id=UUID(office["id"]),
                    roster_assignment_id=UUID(duty["id"]),
                    attendance_date=start.date(),
                    occurred_at=start,
                    attendance_status="present",
                    status="active",
                    attendance_type="check_in",
                    actual_check_in=start,
                    scheduled_check_out=end,
                    policy_snapshot={"allowed_late_checkout_minutes": 15},
                    idempotency_key=uuid4().hex,
                )
            )

    asyncio.run(check_in())
    now = end + timedelta(minutes=15)
    assert not categories()
    now += timedelta(seconds=1)
    assert categories() == {"missing_out"}
    assert not categories("2032-01-01")


def test_gps_retry_is_observed_once_without_consuming_session(
    client, seed, employee, monkeypatch, tmp_path
):
    from app.attendance.schemas import VersionRules
    from app.core.config import get_settings
    from app.models.entities import AttendancePolicyVersion
    from tests.biometric_fixtures import make_frame
    from tests.test_policy_runtime import add_policy_duty

    monkeypatch.setattr(get_settings(), "attendance_evidence_enabled", True)
    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(get_settings(), "attendance_evidence_storage_backend", "local")
    org = seed["org"].id

    async def setup():
        async with AsyncSession(engine) as db, db.begin():
            await add_policy_duty(db, org, employee)
            db.add(
                AttendancePolicyVersion(
                    organization_id=org,
                    series_id=uuid4(),
                    name="GPS",
                    code="GPS",
                    version=1,
                    status="active",
                    approval_status="approved",
                    reason="Synthetic retry",
                    effective_from=datetime.now(UTC).date() - timedelta(days=1),
                    rules=VersionRules(
                        biometric_required=False, liveness_required=False
                    ).model_dump(),
                )
            )

    asyncio.run(setup())
    headers = employee["headers"]
    base = "/api/v1/attendance/"
    session = client.post(base + "sessions", headers=headers, json={"event_type": "check_in"})
    assert session.status_code == 201, session.text
    body = session.json()
    captured = datetime.now(UTC).isoformat()
    data = {
        "session_id": body["id"],
        "session_token": body["session_token"],
        "idempotency_key": str(uuid4()),
        "latitude": -6.2,
        "longitude": 106.8,
        "gps_accuracy_meters": 1000,
        "is_mock_location": False,
        "gps_captured_at": captured,
        "device_timestamp": captured,
        "time_exception_reason": "Synthetic",
        "selfie_frame": make_frame(40),
    }
    for _ in range(2):
        response = client.post(base + "check-in", headers=headers, json=data)
        assert response.status_code == 422, response.text
        assert response.json()["code"] == "attendance_location_retry"

    async def check():
        async with AsyncSession(engine) as db:
            assert await db.scalar(select(AttendanceRecord.id)) is None
            rows = (await db.scalars(select(AttendanceException))).all()
            assert len(rows) == 1 and rows[0].code == "gps_retry"
            assert rows[0].status == "resolved"
            assert set(rows[0].details) == {"office_id", "workday", "service_line", "duty"}
            assert rows[0].details["duty"] == body["policy"]["assignment_id"]

    asyncio.run(check())
    day = body["policy"]["workday"]
    rows = client.get(
        URL, headers=auth_headers(client), params={"date_from": day, "date_to": day}
    ).json()["items"]
    assert next(r for r in rows if r["category"] == "gps")["occurrences"] == 1
    response = client.post(
        base + "check-in", headers=headers, json={**data, "gps_accuracy_meters": 10}
    )
    assert response.status_code == 200, response.text

    out_session = client.post(base + "sessions", headers=headers, json={"event_type": "check_out"})
    assert out_session.status_code == 201, out_session.text
    out = out_session.json()
    attempt = client.post(
        base + "check-out",
        headers=headers,
        json={
            **data,
            "session_id": out["id"],
            "session_token": out["session_token"],
            "idempotency_key": str(uuid4()),
            "is_mock_location": True,
        },
    )
    assert attempt.status_code == 422 and attempt.json()["code"] == "attendance_location_retry"
    items = client.get(
        URL, headers=auth_headers(client), params={"date_from": day, "date_to": day}
    ).json()["items"]
    assert next(r for r in items if r["category"] == "evidence")["risk"] == "high"


def test_overlaps_only_count_conflicting_duties():
    from collections import defaultdict

    groups = defaultdict(set)
    exception_patterns._overlaps(
        [
            ("worker", "west", None, 1, 5),
            ("worker", "east", None, 4, 6),
            ("worker", "east", None, 6, 8),
            ("second", "east", None, 4, 5),
        ],
        groups,
    )
    assert groups == {("west", "overlap"): {("worker", 0)}, ("east", "overlap"): {("worker", 1)}}
