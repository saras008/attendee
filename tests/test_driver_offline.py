import asyncio
import base64
import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import AttendanceRecord, DriverPermit, DriverTrip, Employee, Organization
from tests.conftest import ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL, engine, secondary_headers
from tests.test_device_proofs import LOGIN, installation, sign
from tests.test_driver_trips import fleet as fleet, ROUTE, TRIPS

BASE = "/api/v1/driver"
PERMITS = BASE + "/offline/permits"
SOS = BASE + "/sos"


@pytest.fixture
def mobile(client, seed, fleet, monkeypatch):
    worker, boss, ids, proof, record = fleet
    plan = dict(route=ROUTE, vehicle_id=ids[0])
    assert client.post(PERMITS, headers=worker["headers"], json=plan).status_code == 403
    for flag in ("device_proofs_enabled", "device_registration_enabled"):
        monkeypatch.setattr(get_settings(), flag, True)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)
    credentials = dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD, installation=device)
    device["proof"] = sign(key, client.post(LOGIN, json=credentials).json())
    headers = {"Authorization": "Bearer "+client.post(LOGIN, json=credentials).json()["access_token"]}
    assert client.post(PERMITS, headers=headers, json=plan).status_code == 403

    async def enable():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            org.driver_settings = dict(org.driver_settings, offline=True)
            row = await db.get(AttendanceRecord, UUID(record))
            row.policy_snapshot = dict(row.policy_snapshot, allow_offline_submission=True, offline_window_minutes=1440)
            await db.commit()
    asyncio.run(enable())
    res = client.post(PERMITS, headers=headers, json=plan)
    assert res.status_code == 200, res.text
    permit = res.json()["id"]
    assert client.post(PERMITS, headers=headers, json=plan).json()["id"] == permit
    url = BASE + "/offline/"+permit+"/sync"

    def signed(i, action, at=None, **kwargs):
        now = (at or datetime.now(timezone.utc)).isoformat()
        body = dict(point=dict(proof["point"], captured_at=now), **kwargs)
        if action in ("start", "complete", "interrupt"):
            body.update(photo=proof["photo"], source="camera")
        if action != "start":
            body["action"] = action
        text = json.dumps(dict(sequence=i, at=now, action=action, body=body))
        digest = hashlib.sha256(text.encode()).hexdigest()
        message = f"smart-attendance/v1/offline/{permit}/{digest}".encode()
        signature = key.sign(message, ec.ECDSA(hashes.SHA256()))
        return dict(signed_capture=text, signature=base64.b64encode(signature).decode())

    return headers, permit, signed, lambda body: client.post(url, headers=headers, json=body)


def test_signed_driver_trip(client, fleet, mobile):
    h, permit, signed, sync = mobile
    event = signed(0, "start", km=100)
    assert sync(dict(event, signature="bad")).status_code == 403
    assert sync(signed(0, "start", datetime.now(timezone.utc)-timedelta(hours=25), km=100)).status_code == 409
    assert sync(signed(1, "wait")).status_code == 409
    res = sync(event)
    assert res.status_code == 200, res.text
    assert sync(event).json()["status"] == "duplicate"
    assert sync(signed(0, "start", km=110)).status_code == 409
    assert sync(signed(1, "wait")).json()["status"] == "waiting"
    assert client.post("/api/v1/attendance/sessions", headers=h, json=dict(event_type="check_out")).status_code == 409
    assert sync(signed(2, "resume")).status_code == 200
    end = signed(3, "complete", km=130)
    assert sync(end).json()["status"] == "submitted"
    assert sync(end).json()["status"] == "duplicate"
    monitor = client.get(BASE+"/monitor", headers=fleet[1]).json()
    assert monitor["issues"][0]["flags"] == ["offline"]
    assert client.get(TRIPS+"/"+permit+"/evidence/start", headers=h).status_code == 200
    assert client.get(TRIPS+"/"+permit+"/evidence/end", headers=h).status_code == 200
    assert client.post(TRIPS+"/"+permit+"/review", headers=fleet[1],
        json=dict(action="approve", note="Bukti sesuai")).status_code == 200


def test_conflicting_offline_evidence(client, seed, fleet, mobile):
    h, permit, signed, sync = mobile
    worker, boss, ids, proof, record = fleet
    assert sync(signed(0, "start", km=100)).status_code == 200
    async def conflicting():
        async with AsyncSession(engine) as db:
            other = Employee(organization_id=seed["org"].id, employee_number="OTHER", full_name="Other", service_line="driver")
            db.add(other)
            await db.flush()
            now = datetime.now(timezone.utc)
            row = AttendanceRecord(employee_id=other.id, organization_id=other.organization_id, office_id=UUID(worker["office_id"]),
                attendance_type="check_in", occurred_at=now, actual_check_in=now, attendance_date=now.date(),
                idempotency_key=str(uuid4()), service_line_at_entry="driver")
            db.add(row)
            await db.flush()
            trip = DriverTrip(id=uuid4(), organization_id=other.organization_id, employee_id=other.id, attendance_id=row.id,
                office_id=row.office_id, vehicle_id=UUID(ids[0]), route=ROUTE, status="driving",
                started_at=now, start_km=100, flags=[], events=[], start_photo=b"original")
            db.add(trip)
            await db.commit()
    asyncio.run(conflicting())
    assert sync(signed(1, "complete", km=115)).status_code == 200
    async def verify():
        async with AsyncSession(engine) as db:
            rows = list(await db.scalars(select(DriverTrip)))
            assert len(rows)==2 and all("vehicle_conflict" in t.flags for t in rows)
            for trip in rows:
                await db.refresh(trip, ["start_photo"])
                assert trip.start_photo
    asyncio.run(verify())


def test_driver_sos(client, seed, fleet):
    worker, boss, ids, proof, _ = fleet
    h = worker["headers"]
    outsider = secondary_headers(client, seed, email="stranger@example.com", roles=["supervisor"])
    trip = client.post(TRIPS, headers=h, json=dict(proof, route=ROUTE, vehicle_id=ids[0], km=100)).json()
    now = datetime.now(timezone.utc)
    form = dict(id=str(uuid4()), at=now.isoformat(), category="breakdown")
    assert client.post(SOS, headers=h, json=dict(form, at=(now-timedelta(minutes=5)).isoformat())).status_code == 422
    item = client.post(SOS, headers=h, json=form).json()
    assert "_request_digest" not in item
    assert client.post(SOS, headers=h, json=dict(form, note="changed")).status_code == 409
    assert item["trip_id"] == trip["id"] and item["plate"] and item["location"]["latitude"] == -6.2
    assert client.post(SOS, headers=h, json=form).json()["id"] == item["id"]
    assert not client.get(BASE+"/monitor", headers=outsider).json()["sos"]
    assert len(client.get(BASE+"/monitor", headers=boss).json()["sos"]) == 1
    path = SOS+"/"+item["id"]
    assert client.post(path+"/acknowledge", headers=outsider).status_code == 403
    assert client.post(path+"/acknowledge", headers=boss).status_code == 200
    assert client.post(path+"/resolve", headers=boss).status_code == 200
    assert client.get(SOS, headers=h).json()[0]["status"] == "resolved"


def test_mock_push_delivery(client, seed, fleet, monkeypatch):
    from app.attendance.services import policy_notices
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from app.driver.reminders import queue_open_duties

    worker, boss, _, _, _ = fleet
    now = datetime.now(timezone.utc)
    assert client.post(SOS, headers=worker["headers"], json=dict(id=str(uuid4()),
                       at=now.isoformat(), category="medical")).status_code == 200
    assert client.get(SOS+"/context", headers=worker["headers"]).json()["alerts"][0]["category"] == "medical"
    inbox = "/api/v1/admin/attendance-policies/notices"
    result = client.get(inbox, headers=boss)
    assert result.status_code == 200 and any("SOS Driver" in n["message"] for n in result.json())
    settings = get_settings()
    monkeypatch.setattr(settings, "policy_push_url", "https://push.invalid/")
    monkeypatch.setattr(settings, "policy_push_token", "synthetic")
    monkeypatch.setattr(settings, "device_notifications_enabled", False)
    monkeypatch.setattr(policy_notices, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    attempts = []

    async def mock_post(self, url, *, headers, json):
        import httpx
        attempts.append(headers["Idempotency-Key"])
        assert url == "https://push.invalid/" and "latitude" not in json
        return httpx.Response(503 if len(attempts)==1 else 200, request=httpx.Request("POST", url))

    monkeypatch.setattr(policy_notices.httpx.AsyncClient, "post", mock_post)
    async def deliver():
        async with AsyncSession(engine) as db:
            org = await db.get(Organization, seed["org"].id)
            for _ in range(2):
                await queue_open_duties(db, org, now+timedelta(days=1))
            await db.commit()
        for _ in range(3):
            await policy_notices.run(check_expiry=False)
        assert len(attempts) == 3 and attempts[0] == attempts[-1]
    asyncio.run(deliver())


def test_expired_and_revoked_permit(seed, mobile, monkeypatch):
    from app.driver import offline
    from app.models.entities import PersonalBinding, User
    from app.services.personal_bindings import restrict_binding

    _, permit, signed, sync = mobile
    now = datetime.now(timezone.utc)
    capture = signed(0, "start", now, km=100)
    late = now + timedelta(hours=25)
    monkeypatch.setattr(offline, "utcnow", lambda: late)
    assert sync(capture).status_code == 409
    assert sync(signed(0, "start", late, km=100)).status_code == 409

    async def revoke():
        async with AsyncSession(engine) as db:
            grant = await db.get(DriverPermit, UUID(permit))
            assert not grant.digests
            binding = await db.get(PersonalBinding, grant.binding_id)
            await restrict_binding(db, user=await db.get(User, binding.user_id), binding_id=binding.id,
                                   actor_id=seed["admin"].id, state="suspended", reason="Synthetic loss")
            await db.commit()
    asyncio.run(revoke())
    monkeypatch.setattr(offline, "utcnow", lambda: now)
    assert sync(capture).status_code == 401


def test_supervisor_recovers_lost_device(client, seed, fleet, mobile):
    headers, key, signed, sync = mobile
    boss = fleet[1]
    start = signed(0, "start", km=100)
    assert sync(start).status_code == 200
    assert sync(signed(1, "wait")).status_code == 200
    path = BASE + "/offline/" + key + "/recover"
    form = dict(ended_at=datetime.now(timezone.utc).isoformat(), reason="Perangkat hilang")
    outsider = secondary_headers(client, seed, email="outsider@example.com", roles=["supervisor"])
    for actor in (headers, outsider):
        assert client.post(path, headers=actor, json=form).status_code == 403
    assert client.get(BASE + "/monitor", headers=boss).json()["drivers"][0]["offline_permit_id"] == key
    response = client.post(path, headers=boss, json=form)
    assert response.status_code == 200, response.text
    assert client.post(path, headers=boss, json=form).json() == response.json()
    assert client.post(path, headers=boss, json=dict(form, reason="Changed")).status_code == 409
    assert sync(start).json()["status"] == "duplicate"
    assert sync(signed(2, "resume")).status_code == 409
    assert client.get(TRIPS + "/" + key + "/evidence/start", headers=boss).status_code == 200
    assert "manual_recovery" in client.get(BASE + "/monitor", headers=boss).json()["issues"][0]["flags"]
    assert client.post("/api/v1/attendance/sessions", headers=headers, json=dict(event_type="check_out")).status_code == 201
