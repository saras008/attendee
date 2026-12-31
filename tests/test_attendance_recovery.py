import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.attendance_engine import _check_location_evidence, _time_gate, _decide
from app.core.exceptions import ConflictError, ValidationError
from app.models.entities import AttendanceRecord
from tests.conftest import auth_headers, engine


def test_location_age_and_mocked_position():
    now = datetime.now(timezone.utc)
    rules = dict(max_gps_age_seconds=30, detect_mock_location=True)
    fix = SimpleNamespace(gps_captured_at=now - timedelta(seconds=30), is_mock_location=False)
    _check_location_evidence(fix, rules, now)
    with pytest.raises(ValidationError, match="lokasi"):
        _check_location_evidence(fix, rules, now + timedelta(microseconds=1))
    fix.is_mock_location = True
    with pytest.raises(ValidationError):
        _check_location_evidence(fix, rules, now)


def test_unscheduled_requires_face_location_reason_and_review():
    rules = dict(allow_unscheduled_attendance=True, policy_versions=["v1"], biometric_required=True, geofence_required=True)
    args = SimpleNamespace(non_work_reason="no_schedule_assignment"), "check_in", datetime.now(timezone.utc)
    for key in ("allow_unscheduled_attendance", "biometric_required", "geofence_required"):
        with pytest.raises(ConflictError):
            _time_gate(*args, {**rules, key: False}, "Piket")
    with pytest.raises(ValidationError):
        _time_gate(*args, rules, " ")
    codes = _time_gate(*args, rules, "Piket")
    result = _decide(SimpleNamespace(exception_codes=[]), non_work_reason=None,
                     geo=SimpleNamespace(status="inside"), bio=SimpleNamespace(status="verified"),
                     values=rules, gate_codes=codes)
    assert result[:2] == ("pending_review", "pending")
    failed = _decide(SimpleNamespace(exception_codes=[]), non_work_reason=None,
                     geo=SimpleNamespace(status="inside"), bio=SimpleNamespace(status="review_required"),
                     values=rules, gate_codes=codes)
    assert failed[0] == "rejected"


@pytest.mark.parametrize("overlap", [False, True])
def test_missing_checkout_request(client, seed, employee, overlap):
    start = datetime.now(timezone.utc) - timedelta(days=2)
    key = uuid4()

    async def insert():
        async with AsyncSession(engine) as db:
            db.add(AttendanceRecord(
                id=key, organization_id=seed["org"].id, employee_id=UUID(employee["employee_id"]),
                office_id=UUID(employee["office_id"]), attendance_type="check_in", status="active",
                occurred_at=start, received_at=start, attendance_date=start.date(), actual_check_in=start,
                scheduled_check_out=start + timedelta(hours=8), attendance_status="present",
                idempotency_key=str(key),
            ))
            if overlap:
                later = start + timedelta(hours=7)
                db.add(AttendanceRecord(
                    organization_id=seed["org"].id, employee_id=UUID(employee["employee_id"]),
                    office_id=UUID(employee["office_id"]), attendance_type="check_in", status="active",
                    occurred_at=later, received_at=later, attendance_date=start.date() + timedelta(days=1),
                    actual_check_in=later, attendance_status="present", idempotency_key=str(uuid4()),
                ))
            await db.commit()

    asyncio.run(insert())
    url = f"/api/v1/attendance/records/{key}"
    headers = employee["headers"]
    data = dict(actual_check_out=(start + timedelta(hours=8)).isoformat(), reason="GPS mati", evidence="Log piket 12")

    def submit(**changes):
        return client.post(url + "/checkout-corrections", headers=headers, json={**data, **changes})

    assert submit(evidence="   ").status_code == 422
    assert submit(reason="   ").status_code == 422
    assert submit(actual_check_out=start.isoformat()).status_code == 422
    response = submit()
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "pending"
    assert submit().status_code == 409
    row = client.get(url, headers=headers).json()
    assert row["actual_check_out"] is None
    assert "missing_check_out" in row["exception_codes"]
    assert datetime.fromisoformat(row["checkout_deadline"]) == start + timedelta(hours=10)
    review = "/api/v1/attendance/checkout-corrections/" + response.json()["id"] + "/review"
    decision = {"decision": "approve"}
    assert client.post(review, headers=headers, json=decision).status_code == 403
    admin = auth_headers(client)
    pending = client.get(url + "/checkout-corrections", headers=admin)
    assert pending.status_code == 200, pending.text
    assert pending.json()[0]["evidence"] == data["evidence"]
    accepted = client.post(review, headers=admin, json=decision)
    if overlap:
        assert accepted.status_code == 409, accepted.text
        assert client.get(url, headers=headers).json()["actual_check_out"] is None
        rejected = client.post(review, headers=admin, json={"decision": "reject", "comments": "Overlap"})
        assert rejected.json()["status"] == "rejected"
        return
    assert accepted.status_code == 200, accepted.text
    assert client.post(review, headers=admin, json=decision).status_code == 409
    row = client.get(url, headers=headers).json()
    assert datetime.fromisoformat(row["actual_check_out"]) == start + timedelta(hours=8)
    assert row["actual_work_minutes"] == 480
