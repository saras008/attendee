import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import AttendanceEvent, AttendanceSyncBatch
from app.services import mobile_health
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_device_replacements import old  # noqa: F401


def test_health_isolation(client, seed, enrolled_employee, old, monkeypatch):  # noqa: F811
    org, other = seed["org"].id, seed["other"].id
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="health@example.com", roles=["hr_admin"])
    old.device["app_version"] = "1.2.0+12"
    employee = old.headers()

    async def submit():
        person = UUID(enrolled_employee["employee_id"])
        now = datetime.now(UTC)
        async with AsyncSession(engine) as db:
            for index, status in enumerate(("present", "rejected", "pending_review", "present")):
                when = now - timedelta(hours=25 if index == 3 else 1)
                db.add(
                    AttendanceEvent(
                        organization_id=org,
                        employee_id=person,
                        event_type="check_in",
                        server_received_at=when,
                        event_timestamp=when,
                        idempotency_key=f"private-{index}",
                        biometric_status="not_required",
                        geofence_status="inside",
                        metadata_json={"attendance_status": status},
                    )
                )
            db.add(
                AttendanceSyncBatch(
                    organization_id=org,
                    employee_id=person,
                    batch_id="private",
                    received_at=now,
                    item_count=1,
                    processing_status="failed",
                )
            )
            await db.commit()

    asyncio.run(submit())

    def get(source, actor=hr, tenant=org):
        return client.get(f"/api/v1/admin/mobile-config/health/{tenant}/{source}", headers=actor)

    for source in ("devices", "attendance", "sync"):
        assert get(source, employee).status_code == 403
        assert get(source, hr, other).status_code == 404
        result = get(source)
        assert result.status_code == 200, result.text
        assert "no-store" in result.headers["cache-control"]
        assert "private" not in result.text and enrolled_employee["employee_id"] not in result.text
        assert result.json()["reported_at"]
        empty = get(source, admin, other).json()
        assert empty["reported_at"] is None
    assert get("devices").json()["versions"] == {"1.2.0+12": 1}
    assert get("devices").json()["crash_free_percent"] is None
    attendance = get("attendance").json()
    assert attendance["total"] == 3 and attendance["success_percent"] == 33.33
    assert attendance["sites"] == [{"site": None, "review": 1, "rejected": 1}]
    assert get("attendance", admin, other).json()["success_percent"] is None
    assert get("sync").json()["failed"] == 1 and get("sync").json()["local_queue"] is None

    async def down(*_):
        raise TimeoutError

    monkeypatch.setattr(mobile_health, "devices", down)
    assert get("devices").status_code == 503
    assert get("sync").json()["failed"] == 1


def test_mobile_queue(client, seed, enrolled_employee, old, monkeypatch):  # noqa: F811
    import base64
    import json
    from uuid import uuid4

    org = seed["org"].id
    hr = secondary_headers(client, seed, email="alerts@example.com", roles=["hr_admin"])
    actor = old.headers()
    token = actor["Authorization"].split(".")[1]
    binding = json.loads(base64.urlsafe_b64decode(token + "==="))["binding"]
    path = "/api/v1/devices/queue-report"
    base = f"/api/v1/admin/mobile-config/health/{org}"
    body = {"pending": 2, "age_seconds": 3601, "binding": binding}
    assert (
        client.post(path, headers=actor, json={**body, "binding": str(uuid4())}).status_code == 403
    )
    assert client.post(path, headers=actor, json=body).status_code == 200

    def latest():
        group = client.get(base + "/incidents", headers=hr).json()["groups"][0]
        return group["queues"][0], group["alerts"]

    assert (
        client.post(path, headers=actor, json={**body, "error_category": "raw message"}).status_code
        == 422
    )
    details = {**body, "last_attempt_age_seconds": 45, "error_category": "timeout"}
    assert client.post(path, headers=actor, json=details).status_code == 200
    report, alerts = latest()
    assert report["error_category"] == "timeout"
    assert (
        datetime.fromisoformat(report["contact"])
        - datetime.fromisoformat(report["last_attempt_at"])
    ).total_seconds() == 45
    assert len(alerts) == 1 and alerts[0]["severity"] == 2
    retry = base + "/retry/" + report["ticket"]
    assert client.post(retry, headers=hr).status_code == 403

    async def verified(*_):
        pass

    monkeypatch.setattr("app.api.v1.endpoints.mobile_config.require_step_up", verified)
    assert (
        client.post(retry.replace(str(org), str(seed["other"].id)), headers=hr).status_code == 404
    )
    first = client.post(retry, headers=hr).json()
    assert first == client.post(retry, headers=hr).json()
    assert latest()[0]["state"] == "requested"
    command = client.post(path, headers=actor, json=body).json()
    assert command["retry_id"] == first["retry_id"]
    assert client.post(path, headers=actor, json={**body, **command}).json()["retry_id"] is None
    assert latest()[0]["state"] == "attempted"
    assert (
        client.post(path, headers=actor, json={**body, "pending": 0, "age_seconds": 0}).status_code
        == 200
    )
    assert latest()[0]["state"] == "empty" and not latest()[1]


def test_snapshot(tmp_path, monkeypatch):
    import json
    from uuid import uuid4

    from scripts.pilot_metrics import DEMO_ORG, synthetic

    data = synthetic()
    now = datetime.fromisoformat(data["end"])
    monkeypatch.setenv("MOBILE_PILOT_EXPORT_DIR", str(tmp_path))
    path = tmp_path / f"{DEMO_ORG}.json"
    assert mobile_health.pilot_snapshot(DEMO_ORG, now) is None
    group = data["cohorts"][0]
    group["submissions"] = group["submissions"][:20] + group["submissions"][100:]
    for n in (1, 2):
        group["receipts"] = group["receipts"][: 20 - n]
        group["submissions"][20 - n]["outcome"] = "technical"
        path.write_text(json.dumps(data))
        result = mobile_health.pilot_snapshot(DEMO_ORG, now)["overall"]
        assert result["technical_10m"]["total"] == 20
        assert bool(result["alerts"]) == (n == 2)
    assert mobile_health.pilot_snapshot(DEMO_ORG, now + timedelta(minutes=6)) is None
    data["organization"] = str(uuid4())
    path.write_text(json.dumps(data))
    assert mobile_health.pilot_snapshot(DEMO_ORG, now) is None


def test_pilot_health_checks_every_office_and_diagnostic_timestamp(
    seed, employee, tmp_path, monkeypatch
):
    import json

    from scripts.pilot_metrics import synthetic

    org = seed["org"].id
    path = tmp_path / f"{org}.json"
    monkeypatch.setenv("MOBILE_PILOT_EXPORT_DIR", str(tmp_path))
    batch = synthetic()
    now = datetime.fromisoformat(batch["end"])
    batch["organization"] = str(org)
    group = batch["cohorts"][0]
    group["site"] = employee["office_id"]

    async def check(at=now):
        path.write_text(json.dumps(batch))
        async with AsyncSession(engine) as db:
            devices = await mobile_health.devices(db, org, at)
            incidents = await mobile_health.incidents(db, org, at)
            return devices, incidents

    devices, incidents = asyncio.run(check())
    assert devices["crash_free_percent"] == 99.5
    assert devices["diagnostics"]["sessions"] == 201
    assert devices["diagnostics"]["measured"] == 200
    assert devices["diagnostics"]["reported_at"] == now
    assert incidents["pilot_available"]
    devices, incidents = asyncio.run(check(now + timedelta(seconds=31)))
    assert not incidents["pilot_available"] and devices["crash_free_percent"] == 99.5
    group["reported"]["diagnostics"] = (now - timedelta(minutes=5)).isoformat()
    devices, _ = asyncio.run(check(now + timedelta(seconds=1)))
    assert devices["diagnostics"] is None and devices["crash_free_percent"] is None
    group["reported"]["diagnostics"] = batch["end"]
    group["measured"] = group["crashed_sessions"] = 0
    assert asyncio.run(check())[0]["diagnostics"] is None
    group["measured"] = 200
    group["site"] = str(UUID(int=2))
    devices, incidents = asyncio.run(check())
    assert devices["crash_free_percent"] is None and not incidents["pilot_available"]
