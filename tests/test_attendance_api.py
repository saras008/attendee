import asyncio
from datetime import date, datetime, timedelta, timezone
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceException, AttendanceRecord
from tests.conftest import auth_headers, engine


def test_duration_exception_filters_count_and_paginate_completed_records(client, seed, employee):
    start = datetime(2026, 1, 5, 8, tzinfo=timezone.utc)

    async def insert_records():
        async with AsyncSession(engine) as db:
            for index, (early, target, actual, completed, status) in enumerate([
                (25, 480, 480, True, "present"),
                (0, 540, 480, True, "present"),
                (25, 540, 480, True, "pending_review"),
                (25, 540, 480, True, "rejected"),
                (25, 540, 0, False, "present"),
                (0, None, 400, True, "present"),
            ]):
                db.add(AttendanceRecord(
                    organization_id=seed["org"].id,
                    employee_id=UUID(employee["employee_id"]),
                    office_id=UUID(employee["office_id"]),
                    attendance_type="check_in", status="active",
                    occurred_at=start, received_at=start + timedelta(seconds=index),
                    attendance_date=date(2026, 1, 5) + timedelta(days=index), actual_check_in=start,
                    actual_check_out=start + timedelta(minutes=actual) if completed else None,
                    target_work_minutes=target, actual_work_minutes=actual,
                    early_departure_minutes=early, attendance_status=status,
                    idempotency_key=f"duration-test-{index}",
                ))
            db.add(AttendanceRecord(
                organization_id=seed["org"].id, employee_id=UUID(employee["employee_id"]),
                office_id=UUID(employee["office_id"]), attendance_type="check_in",
                status="rejected", occurred_at=start, received_at=start + timedelta(hours=1),
                attendance_date=date(2026, 1, 5), attendance_status="rejected",
                idempotency_key="duration-test-rejected-same-day",
            ))
            await db.commit()

    asyncio.run(insert_records())
    headers = auth_headers(client)
    primary = client.get("/api/v1/attendance/records", headers=headers, params={
        "primary_only": True, "date_from": "2026-01-05", "date_to": "2026-01-05",
        "search": "Attendance Office",
    })
    assert primary.status_code == 200, primary.text
    assert primary.json()["total"] == 1
    row = primary.json()["items"][0]
    assert row["attendance_status"] == "present"
    attempts = client.get(f"/api/v1/attendance/records/{row['id']}/attempts", headers=headers)
    assert attempts.status_code == 200, attempts.text
    assert [attempt["attendance_status"] for attempt in attempts.json()] == ["rejected"]
    for exception, expected in [("early_departure", [60, 0]), ("work_shortfall", [60, 60])]:
        for page, shortage in enumerate(expected, start=1):
            response = client.get("/api/v1/attendance/records", headers=headers, params={
                "duration_exception": exception, "page": page, "page_size": 1,
            })
            assert response.status_code == 200, response.text
            assert response.json()["total"] == 2
            assert response.json()["items"][0]["work_shortfall_minutes"] == shortage


def test_enrolled_employee_checks_in_without_biometric_when_feature_disabled(client, seed, enrolled_employee):
    from app.biometrics.services.pipeline import get_face_pipeline

    client.app.dependency_overrides.pop(get_face_pipeline, None)
    headers = enrolled_employee["headers"]
    created = client.post(
        "/api/v1/attendance/sessions", json={"event_type": "check_in"}, headers=headers,
    )
    assert created.status_code == 201, created.text
    session = created.json()

    response = client.post(
        "/api/v1/attendance/check-in",
        json={
            "session_id": session["id"],
            "session_token": session["session_token"],
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 10,
            "device_timestamp": datetime.now(timezone.utc).isoformat(),
            "idempotency_key": "checkin-fixture-0001",
        },
        headers=headers,
    )
    assert response.status_code in (200, 201), response.text
    result = response.json()
    assert result["attendance_id"]
    assert result["event_id"]

    live = client.get(
        "/api/v1/attendance/records",
        params={
            "date_from": datetime.now(ZoneInfo(seed["org"].timezone)).date().isoformat(),
            "date_to": datetime.now(ZoneInfo(seed["org"].timezone)).date().isoformat(),
        },
        headers=auth_headers(client),
    )
    assert live.status_code == 200, live.text
    ids = {item["id"] for item in live.json()["items"]}
    assert result["attendance_id"] in ids
    mine = client.get("/api/v1/attendance/records/me", headers=headers)
    assert mine.status_code == 200, mine.text
    assert [record["id"] for record in mine.json()["items"]] == [result["attendance_id"]]


def test_site_geofence_reject_and_review_allow_safe_check_in_retry(client, seed, enrolled_employee):
    admin = auth_headers(client)
    headers = enrolled_employee["headers"]
    day = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    session_url = "/api/v1/attendance/sessions"
    checkin_url = "/api/v1/attendance/check-in"

    def new_session():
        response = client.post(session_url, json={"event_type": "check_in"}, headers=headers)
        assert response.status_code == 201, response.text
        session = response.json()
        return {
            "session_id": session["id"], "session_token": session["session_token"],
            "latitude": -6.2, "longitude": 107.8, "gps_accuracy_meters": 10,
            "device_timestamp": datetime.now(timezone.utc).isoformat(), "idempotency_key": str(uuid4()),
        }, session["office_id"]

    draft, office_id = new_session()
    created = client.post("/api/v1/admin/attendance-policies", headers=admin, json={
        "name": "Uji radius site", "code": "GEOFENCE-SITE",
        "office_id": office_id, "biometric_required": False, "liveness_required": False,
        "geofence_radius_meters": 100, "outside_geofence_action": "reject",
        "effective_from": str(day), "effective_until": str(day + timedelta(days=1)),
    })
    assert created.status_code == 201, created.text
    rejected = client.post(checkin_url, headers=headers, json=draft)
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["attendance_status"] == "rejected"
    assert "outside_geofence_rejected" in rejected.json()["exceptions"]

    policy = client.patch(f"/api/v1/admin/attendance-policies/{created.json()['id']}", headers=admin,
                          json={"outside_geofence_action": "review"})
    assert policy.status_code == 200, policy.text
    draft, _ = new_session()
    inaccurate = client.post(checkin_url, headers=headers, json={**draft, "gps_accuracy_meters": 5000})
    assert inaccurate.status_code == 422, inaccurate.text
    assert inaccurate.json()["code"] == "attendance_location_retry"
    missing_reason = client.post(checkin_url, headers=headers, json=draft)
    assert missing_reason.status_code == 422, missing_reason.text
    assert missing_reason.json()["code"] == "attendance_outside_reason_required"

    reason = "Ditugaskan membantu di lokasi klien"
    submitted = client.post(checkin_url, headers=headers, json={**draft, "outside_geofence_reason": reason})
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["attendance_status"] == "pending_review"

    async def submitted_reason():
        async with AsyncSession(engine) as db:
            result = await db.scalar(select(AttendanceException).where(
                AttendanceException.attendance_record_id == UUID(submitted.json()["attendance_id"]),
                AttendanceException.code == "outside_geofence",
            ))
            return result.details["employee_reason"]

    assert asyncio.run(submitted_reason()) == reason


def test_checkout_geofence_rejection_and_review_preserve_confirmed_check_in(client, seed, enrolled_employee):
    admin = auth_headers(client)
    employee_headers = enrolled_employee["headers"]
    day = datetime.now(ZoneInfo(seed["org"].timezone)).date()
    original = datetime.now(timezone.utc) - timedelta(hours=1)
    office_id = enrolled_employee["office_id"]

    async def seed_checkin():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            record = AttendanceRecord(
                organization_id=seed["org"].id, employee_id=UUID(enrolled_employee["employee_id"]),
                office_id=UUID(office_id), attendance_type="check_in", status="active",
                occurred_at=original, attendance_date=day, actual_check_in=original,
                check_in_status="accepted", attendance_status="present", approval_status="approved",
                idempotency_key=str(uuid4()),
            )
            db.add(record)
            await db.commit()
            return record.id

    record_id = asyncio.run(seed_checkin())
    created = client.post("/api/v1/admin/attendance-policies", headers=admin, json={
        "name": "Uji kebijakan pulang", "code": "CHECKOUT-RADIUS", "office_id": office_id,
        "biometric_required": False, "liveness_required": False, "allow_offline_submission": True,
        "outside_geofence_action": "reject", "effective_from": str(day),
        "effective_until": str(day + timedelta(days=1)),
    })
    assert created.status_code == 201, created.text
    policy_path = f"/api/v1/admin/attendance-policies/{created.json()['id']}"
    base = "/api/v1/attendance"
    review_path = f"{base}/records/{record_id}/review"

    def session_payload():
        response = client.post(f"{base}/sessions", headers=employee_headers, json={"event_type": "check_out"})
        assert response.status_code == 201, response.text
        session = response.json()
        return {
            "session_id": session["id"], "session_token": session["session_token"],
            "latitude": -6.2, "longitude": 107.8, "gps_accuracy_meters": 10,
            "device_timestamp": datetime.now(timezone.utc).isoformat(), "idempotency_key": str(uuid4()),
        }

    def my_record():
        response = client.get(f"{base}/records/me", headers=employee_headers)
        assert response.status_code == 200, response.text
        return next(item for item in response.json()["items"] if item["id"] == str(record_id))

    strict = session_payload()
    rejected = client.post(f"{base}/check-out", headers=employee_headers, json=strict)
    assert rejected.status_code == 200 and rejected.json()["attendance_status"] == "rejected", rejected.text
    retry = client.post(f"{base}/check-out", headers=employee_headers, json=strict)
    assert retry.json()["duplicate"] is True and retry.json()["attendance_status"] == "rejected"
    assert my_record()["actual_check_out"] is None and my_record()["attendance_status"] == "present"
    assert client.patch(policy_path, headers=admin, json={"outside_geofence_action": "review"}).status_code == 200

    draft = session_payload()
    online = {**draft, "outside_geofence_reason": "Selesai bertugas di area klien"}
    response = client.post(f"{base}/check-out", headers=employee_headers, json=online)
    assert response.status_code == 200 and response.json()["attendance_status"] == "pending_review", response.text
    pending = my_record()
    assert pending["actual_check_out"] is None
    assert pending["location_review"]["employee_reason"] == online["outside_geofence_reason"]
    forbidden = client.post(review_path, headers=employee_headers, json={"decision": "approve"})
    assert forbidden.status_code == 403, forbidden.text
    no_note = client.post(review_path, headers=admin, json={"decision": "reject", "comments": "  "})
    assert no_note.status_code == 422, no_note.text
    rejected = client.post(review_path, headers=admin, json={"decision": "reject", "comments": "Site tidak sesuai"})
    assert rejected.status_code == 200, rejected.text
    current = my_record()
    assert current["attendance_status"] == "present" and current["actual_check_out"] is None
    assert current["latest_review_comments"] == "Site tidak sesuai"
    assert datetime.fromisoformat(current["actual_check_in"]) == original

    offline = {**session_payload(), "event_type": "check_out", "client_event_id": str(uuid4()),
               "outside_geofence_reason": "Selesai dari lokasi yang ditugaskan"}
    batch = client.post(f"{base}/sync/batches", headers=employee_headers,
                        json={"batch_id": str(uuid4()), "items": [offline]})
    assert batch.status_code == 200, batch.text
    assert batch.json()["results"][0]["status"] == "pending_review", batch.text
    duplicate = client.post(f"{base}/sync/batches", headers=employee_headers,
                            json={"batch_id": str(uuid4()), "items": [offline]})
    assert duplicate.json()["results"][0]["status"] == "duplicate", duplicate.text

    approved = client.post(review_path, headers=admin, json={"decision": "approve"})
    assert approved.status_code == 200, approved.text
    result = my_record()
    assert datetime.fromisoformat(result["actual_check_in"]) == original
    assert datetime.fromisoformat(result["actual_check_out"]) == datetime.fromisoformat(offline["device_timestamp"])
    assert result["check_out_status"] == "accepted"
    audit = client.get(f"{base}/records/{record_id}/location-audit", headers=admin)
    assert audit.status_code == 200, audit.text
    assert [entry["decision"] for entry in audit.json()["decisions"]] == ["rejected", "approved"]
    assert len(audit.json()["attempts"]) == 3
    filtered = client.get(f"{base}/records", headers=admin, params={"exception_code": "outside_geofence"})
    assert str(record_id) in {entry["id"] for entry in filtered.json()["items"]}


def test_biometric_disabled_session_has_no_challenge(client, seed, enrolled_employee):
    created = client.post(
        "/api/v1/attendance/sessions",
        json={"event_type": "check_in"},
        headers=enrolled_employee["headers"],
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["verification_session_token"] == ""
    assert body["challenge_type"] == ""
    assert body["challenge"] == body["nonce"]


def test_attendance_routes_require_authentication(client, seed):
    assert client.get("/api/v1/attendance/records").status_code == 401
    assert client.get("/api/v1/attendance/overview").status_code == 401


def test_attendance_employee_routes_require_authentication(client, seed):
    assert client.post("/api/v1/attendance/sessions", json={"event_type": "check_in"}).status_code == 401
    assert client.post("/api/v1/attendance/check-in", json={}).status_code == 401
    assert client.post("/api/v1/attendance/sync/batches", json={}).status_code == 401
    assert client.post("/api/v1/attendance/breaks/start", json={}).status_code == 401
    assert client.get("/api/v1/attendance/summary").status_code == 401


def test_admin_without_employee_link_cannot_create_attendance_session(client, seed):
    headers = auth_headers(client)

    response = client.post("/api/v1/attendance/sessions", json={"event_type": "check_in"}, headers=headers)

    assert response.status_code == 403, response.text


def test_admin_without_employee_link_cannot_read_own_summary(client, seed):
    headers = auth_headers(client)

    response = client.get("/api/v1/attendance/summary", headers=headers)

    assert response.status_code == 403, response.text


def test_admin_gets_paginated_attendance_records(client, seed):
    headers = auth_headers(client)

    response = client.get(
        "/api/v1/attendance/records",
        params={"page": 1, "page_size": 20, "attendance_status": "late"},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["items"] == []
    assert body["total"] == 0
    assert body["page"] == 1
    assert body["page_size"] == 20


def test_admin_gets_attendance_overview_for_requested_day(client, seed):
    headers = auth_headers(client)

    response = client.get(
        "/api/v1/attendance/overview",
        params={"date_from": "2026-01-05", "date_to": "2026-01-05"},
        headers=headers,
    )

    assert response.status_code == 200, response.text


def test_attendance_overview_requires_date_range(client, seed):
    headers = auth_headers(client)

    response = client.get("/api/v1/attendance/overview", headers=headers)

    assert response.status_code == 422


def test_employee_reads_own_attendance_summary(client, seed, employee):
    response = client.get("/api/v1/attendance/summary", headers=employee["headers"])

    assert response.status_code == 200, response.text


def test_employee_creates_and_cancels_check_in_session(client, seed, employee):
    headers = employee["headers"]

    created = client.post(
        "/api/v1/attendance/sessions", json={"event_type": "check_in"}, headers=headers,
    )

    assert created.status_code == 201, created.text
    body = created.json()
    assert body["employee_id"] == employee["employee_id"]
    assert body["office_id"] == employee["office_id"]
    assert body["status"] == "issued"

    cancelled = client.delete(f"/api/v1/attendance/sessions/{body['id']}", headers=headers)

    assert cancelled.status_code == 204, cancelled.text


def test_attendance_records_accept_office_and_service_line_filters(client, seed):
    office = client.post(
        f"/api/v1/offices?organization_id={seed['org'].id}",
        headers=auth_headers(client),
        json={"name": "Filter Office", "code": "FILTER", "latitude": -6.2, "longitude": 106.8},
    ).json()
    response = client.get(
        "/api/v1/attendance/records",
        headers=auth_headers(client),
        params={"office_id": office["id"], "service_line": "cleaning"},
    )
    assert response.status_code == 200, response.text
    assert all(row["office_id"] == office["id"] for row in response.json()["items"])


def test_employee_cannot_cancel_another_employees_session(client, seed, employee):
    created = client.post(
        "/api/v1/attendance/sessions", json={"event_type": "check_in"},
        headers=employee["headers"],
    )
    assert created.status_code == 201, created.text
    admin_headers = auth_headers(client)

    response = client.delete(
        f"/api/v1/attendance/sessions/{created.json()['id']}", headers=admin_headers,
    )

    assert response.status_code in {403, 404}, response.text
