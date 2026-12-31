"""Mobile submissions, web decisions and live patterns share one duty."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceRecord
from tests.conftest import auth_headers, engine, secondary_headers

BASE = "/api/v1/attendance"


def test_mobile_request_web_decision_refreshes_overnight_patterns(client, seed, employee):
    key = uuid4()
    start = datetime(2026, 2, 28, 15, tzinfo=UTC)
    end = start + timedelta(hours=8)
    office = employee["office_id"]
    org = seed["org"].id

    async def insert():
        async with AsyncSession(engine) as db, db.begin():
            db.add(
                AttendanceRecord(
                    id=key,
                    organization_id=org,
                    employee_id=UUID(employee["employee_id"]),
                    office_id=UUID(office),
                    attendance_type="check_in",
                    status="active",
                    occurred_at=start,
                    received_at=start,
                    attendance_date=start.date(),
                    actual_check_in=start,
                    scheduled_check_in=start,
                    scheduled_check_out=end,
                    attendance_status="present",
                    idempotency_key=str(key),
                )
            )

    asyncio.run(insert())
    admin = auth_headers(client)
    record = f"{BASE}/records/{key}"

    def patterns():
        date = start.date().isoformat()
        r = client.get(
            BASE + "/exception-patterns",
            headers=admin,
            params={"office_id": office, "date_from": date, "date_to": date},
        )
        assert r.status_code == 200, r.text
        return {i["category"] for i in r.json()["items"]}

    def edition(day):
        res = client.post(
            "/api/v1/reports/editions",
            headers=admin,
            json={"date_from": str(day), "date_to": str(day), "office_id": office},
        )
        assert res.status_code == 201, res.text
        return "/api/v1/reports/editions/" + res.json()["id"]

    def issues(path):
        res = client.get(path + "/checks", headers=admin)
        assert res.status_code == 200, res.text
        return {i["message"]: i for i in res.json()["discrepancies"]}

    current = edition(start.date())
    following = edition(start.date() + timedelta(days=1))
    missing = "Absen pulang belum lengkap"
    gap = issues(current)[missing]
    assert gap["record_id"] == str(key)
    assert gap["targets"] == ["rekap", "payroll", "billing"]
    assert missing not in issues(following)
    assert (
        client.post(current, headers=admin, json={"action": "validate", "version": 1}).status_code
        == 409
    )
    billing = "/api/v1/billing/runs"
    draft = client.post(
        billing,
        headers=admin,
        json={
            "period_start": str(start.date()),
            "period_end": str(start.date()),
            "office_id": office,
            "idempotency_key": str(uuid4()),
        },
    )
    assert draft.status_code == 201, draft.text
    hr = secondary_headers(client, seed, email="approver37@example.com", roles=["hr_admin"])
    decide = billing + "/" + draft.json()["id"] + "/approve"
    blocked = client.post(decide, headers=hr, json={})
    assert blocked.status_code == 409 and missing in blocked.text, blocked.text
    assert "missing_out" in patterns()
    body = {
        "actual_check_out": end.isoformat(),
        "reason": "Perangkat mati",
        "evidence": "Buku piket malam",
    }
    mobile = client.post(record + "/checkout-corrections", headers=employee["headers"], json=body)
    assert mobile.status_code == 201, mobile.text
    assert "Koreksi belum diputuskan" in issues(current)
    assert {"missing_out", "correction"} <= patterns()
    queue = BASE + "/time-corrections"

    def read():
        result = client.get(queue, headers=admin, params={"record_id": str(key)})
        assert result.status_code == 200, result.text
        return result.json()["items"]

    (item,) = read()
    assert item["id"] == mobile.json()["id"] and item["can_decide"]
    path = queue + "/" + item["id"] + "/review"
    decision = {
        "decision": "approve",
        "review_version": item["review_version"],
        "comments": "Buku piket sesuai",
    }
    assert (
        client.post(
            path, headers=admin, json={**decision, "review_version": "obsolete"}
        ).status_code
        == 409
    )
    result = client.post(path, headers=admin, json=decision)
    assert result.status_code == 200, result.text
    assert client.post(path, headers=admin, json=decision).status_code == 409
    assert not read()
    remaining = issues(current)
    assert missing not in remaining and "Koreksi belum diputuskan" not in remaining
    stale = client.post(decide, headers=hr, json={})
    assert stale.status_code == 409 and "Buat ulang" in stale.text, stale.text
    assert "missing_out" not in patterns()
    row = client.get(record, headers=employee["headers"]).json()
    assert datetime.fromisoformat(row["actual_check_out"]) == end
    assert row["attendance_date"] == str(start.date()) and row["actual_work_minutes"] == 480
