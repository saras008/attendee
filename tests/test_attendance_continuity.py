import asyncio
import base64
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import (
    AttendancePolicy, Employee, EmployeeOffice, Office, PersonalBinding, RosterAssignment, RosterPost, User, UserRole,
)
from tests.conftest import ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL, auth_headers, engine, secondary_headers
from tests.test_device_proofs import LOGIN, installation, sign
from tests.biometric_fixtures import frames_for

BASE = "/api/v1/attendance"


def test_emergency_grants_are_bound_to_organization_and_office(client, seed, employee):
    now = datetime.now(timezone.utc)
    endpoint = BASE + "/emergencies"
    payload = dict(employee_id=employee["employee_id"], assignment_id=asyncio.run(roster(seed, employee, now)),
                   identity_check="employee_badge", identity_verified=True, evidence="Test witness statement",
                   event_type="check_in", event_time=(now - timedelta(minutes=10)).isoformat(),
                   reason="Phone lost", idempotency_key=str(uuid4()))
    email = "scoped@primary.example.com"
    actor = secondary_headers(client, seed, email=email, roles=["employee"])
    admin = auth_headers(client)

    async def add_grants(supervisor=False):
        async with AsyncSession(engine) as db:
            user = await db.scalar(select(User).where(User.email == email))
            if supervisor:
                other = Office(organization_id=user.organization_id, name="Other site", code="OTHER",
                               latitude=0, longitude=0)
                db.add(other)
                await db.flush()
                manager = await db.scalar(select(Employee).where(Employee.user_id == user.id))
                subject = await db.get(Employee, UUID(employee["employee_id"]))
                subject.manager_id = manager.id
                db.add(EmployeeOffice(employee_id=manager.id, office_id=UUID(employee["office_id"]),
                                      organization_id=user.organization_id, is_primary=True))
                db.add(UserRole(user_id=user.id, role_id=seed["roles"]["supervisor"].id,
                                organization_id=user.organization_id, office_id=other.id))
            else:
                db.add(UserRole(user_id=user.id, role_id=seed["roles"]["hr_admin"].id,
                                organization_id=seed["other"].id))
            await db.commit()

    asyncio.run(add_grants())
    assert client.get(endpoint + "/assignments", headers=actor).status_code == 403
    assert client.post(endpoint, headers=actor, json=payload).status_code == 403
    created = client.post(endpoint, headers=admin, json=payload)
    assert created.status_code == 201, created.text
    record = BASE + "/records/" + created.json()["attendance_id"]
    for supervisor in (False, True):
        if supervisor:
            asyncio.run(add_grants(supervisor=True))
            assert client.get(endpoint + "/assignments", headers=actor).json() == []
            assert client.post(endpoint, headers=actor, json=payload).status_code == 403
        pending = client.get(BASE + "/approvals/pending", headers=actor)
        if supervisor:
            assert pending.json()["total"] == 0
        else:
            assert pending.status_code == 403
        assert client.get(record + "/emergency", headers=actor).status_code == 403
        assert client.get(record + "/location-audit", headers=actor).status_code == 403
        assert client.post(record + "/review", headers=actor, json={"decision": "approve"}).status_code == 403

    async def authorize_site():
        async with AsyncSession(engine) as db:
            user_id = await db.scalar(select(User.id).where(User.email == email))
            db.add(UserRole(user_id=user_id, role_id=seed["roles"]["supervisor"].id,
                            organization_id=seed["org"].id, office_id=UUID(employee["office_id"])))
            await db.commit()

    asyncio.run(authorize_site())
    assert client.get(endpoint + "/assignments", headers=actor).json()[0]["id"] == payload["assignment_id"]
    assert client.get(BASE + "/approvals/pending", headers=actor).json()["total"] == 1
    assert client.get(record + "/emergency", headers=actor).status_code == 200
    assert client.post(record + "/review", headers=actor, json={"decision": "approve"}).status_code == 200
    audit = client.get(record + "/location-audit", headers=actor).json()
    assert audit["decisions"][0]["approval_level"] == "supervisor"
    checkout = dict(payload, event_type="check_out", event_time=now.isoformat(), idempotency_key=str(uuid4()))
    capture = dict(grant_id=str(uuid4()), client_event_id=str(uuid4()), idempotency_key=str(uuid4()),
                   event_type="check_out", session_id=str(uuid4()), session_token=str(uuid4()),
                   device_timestamp=now.isoformat(), latitude=0, longitude=0, gps_accuracy_meters=10)
    # Local supervision permits witnessing but the foreign HR grant cannot authorize recovery.
    recovery = client.post(endpoint, headers=actor, json=dict(checkout, recovered_capture=capture))
    assert recovery.status_code == 403
    assert client.post(endpoint, headers=actor, json=checkout).status_code == 201


async def roster(seed, employee, now):
    async with AsyncSession(engine, expire_on_commit=False) as db:
        post = RosterPost(organization_id=seed["org"].id, office_id=UUID(employee["office_id"]),
                          name="Test", code="POST")
        db.add(post)
        await db.flush()
        duty = RosterAssignment(organization_id=post.organization_id, office_id=post.office_id,
                                post_id=post.id, employee_id=UUID(employee["employee_id"]),
                                duty_date=now.date(), planned_start=now - timedelta(minutes=30),
                                planned_end=now + timedelta(hours=7))
        db.add(duty)
        await db.commit()
        return str(duty.id)


@pytest.mark.parametrize("recovery,driver", [(False, False), (True, False), (False, True), ("manual", False)])
def test_signed_sync(client, seed, enrolled_employee, monkeypatch, recovery, driver):
    if driver:
        from tests.test_driver_mobile import configure
        asyncio.run(configure(seed, enrolled_employee, unscheduled=True, offline=True))
    if recovery:
        duty = asyncio.run(roster(seed, enrolled_employee, datetime.now(timezone.utc)))
    async def enable():
        async with AsyncSession(engine) as db:
            await db.execute(update(AttendancePolicy).where(
                AttendancePolicy.organization_id == seed["org"].id).values(allow_offline_submission=True))
            await db.commit()

    asyncio.run(enable())
    settings = get_settings()
    monkeypatch.setattr(settings, "attendance_session_ttl_seconds", 600)
    monkeypatch.setattr(settings, "biometric_challenge_ttl_seconds", 120)
    for flag in ("device_proofs_enabled", "device_registration_enabled", "biometric_enabled"):
        monkeypatch.setattr(settings, flag, True)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)
    credentials = dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD, installation=device)
    device["proof"] = sign(key, client.post(LOGIN, json=credentials).json())
    token = client.post(LOGIN, json=credentials).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    session = client.post(BASE + "/sessions", headers=headers, json={"event_type": "check_in"}).json()
    grant = session["offline_grant_id"]
    assert grant
    data = dict(session_id=session["id"], session_token=session["session_token"],
                event_type="check_in", client_event_id=str(uuid4()), idempotency_key=str(uuid4()),
                latitude=-6.2, longitude=106.8, gps_accuracy_meters=10,
                device_timestamp=datetime.now(timezone.utc).isoformat(),
                biometric_evidence=dict(session_token=session["verification_session_token"],
                                        nonce=session["nonce"], challenge_response=session["challenge_type"],
                                        frames=frames_for(session["challenge_type"])))

    if driver:
        data.update(gps_captured_at=data["device_timestamp"], is_mock_location=False)

    def sync(item):
        result = client.post(BASE + "/sync/batches", headers=headers,
                             json={"batch_id": str(uuid4()), "items": [item]})
        assert result.status_code == 200, result.status_code
        return result.json()["results"][0]

    def signed(**changes):
        body = json.dumps({**data, **changes})
        digest = hashlib.sha256(body.encode()).hexdigest()
        message = f"smart-attendance/v1/offline/{grant}/{digest}".encode()
        signature = key.sign(message, ec.ECDSA(hashes.SHA256()))
        return dict(grant_id=grant, signed_capture=body, signature=base64.b64encode(signature).decode())

    item = signed()
    assert sync(data)["rejection_reason"] == "offline_grant_required"
    assert sync({**item, "signed_capture": json.dumps(dict(data, latitude=0))})["rejection_reason"] == "invalid_offline_signature"
    assert sync(signed(device_timestamp=session["expires_at"]))["status"] == "rejected"
    if recovery == "manual":
        from app.attendance.services import sync_service
        queue = BASE + "/sync/queue"
        admin = auth_headers(client)
        foreign = secondary_headers(client, seed, email="foreign@other.example.com",
                                    roles=["hr_admin"], organization_id=seed["other"].id)
        def pending():
            response = client.get(queue, headers=admin)
            assert response.status_code == 200, response.text
            assert grant not in response.text
            assert response.json()["total"] == 1
            return response.json()["items"][0]

        assert pending()["state"] == "waiting"
        assert client.get(queue, headers=foreign).json()["total"] == 0
        assert client.get(queue, headers=headers).status_code == 403
        from app.attendance.schemas import SyncItem
        from app.attendance.services.offline_grants import authorize
        from app.permissions.dependencies import get_tenant_context

        async def boundary():
            async with AsyncSession(engine) as db:
                binding = await db.scalar(select(PersonalBinding))
                actor = await db.get(User, binding.user_id)
                person = await db.get(Employee, binding.employee_id)
                ctx = await get_tenant_context(actor, db)
                evidence = SyncItem.model_validate(item)
                deadline = evidence.device_timestamp + timedelta(hours=24)
                permit, denial, authorized_session = await authorize(db, ctx, person, binding.id, evidence, deadline)
                assert denial is None and str(permit.id) == grant
                assert authorized_session.id == evidence.session_id
                assert authorized_session.employee_id == person.id
                await db.rollback()

        asyncio.run(boundary())
        late = datetime.fromisoformat(data["device_timestamp"]) + timedelta(hours=24, seconds=1)
        monkeypatch.setattr(sync_service, "utcnow", lambda: late)
        for _ in range(2):
            assert sync(item)["rejection_reason"] == "stale_offline_event"
        case = pending()
        assert case["state"] == "manual" and case["case_id"]
        target = queue + "/" + case["case_id"] + "/manual"
        witness = {"reason":"Koneksi putus", "evidence":"Buku jaga diperiksa", "identity_verified": True,
                   "identity_check":"employee_badge"}
        assert client.post(target, headers=foreign, json=witness).status_code == 403
        assert client.post(target, headers=admin, json={**witness,"identity_verified":False}).status_code == 422
        proposed = client.post(target, headers=admin, json=witness)
        assert proposed.status_code == 201, proposed.text
        assert client.post(target, headers=admin, json=witness).status_code == 409
        assert pending()["state"] == "review"
        record_path = BASE + "/records/" + proposed.json()["record_id"]
        timeline = client.get(record_path + "/timeline", headers=admin).json()
        personal = client.get(record_path + "/timeline", headers=headers)
        assert personal.status_code == 200 and personal.json() == timeline
        denied = client.get(record_path + "/timeline", headers=foreign)
        assert denied.status_code == 404
        assert proposed.json()["record_id"] not in denied.text
        assert len(timeline["events"]) == 1
        event = timeline["events"][0]
        assert set(event) == {"id", "at", "kind", "source", "status"}
        assert event["source"] == "emergency"
        assert "Buku jaga" not in str(timeline)
        review = record_path + "/review"
        assert client.post(review,headers=admin,json={"decision":"approve"}).status_code == 403
        hr = secondary_headers(client, seed, email="control@primary.example.com", roles=["hr_admin"])
        assert client.post(review,headers=hr,json={"decision":"approve"}).status_code == 200
        assert client.get(queue, headers=admin).json()["total"] == 0
        return
    if recovery:
        from app.services.personal_bindings import restrict_binding

        async def suspend():
            async with AsyncSession(engine) as db:
                binding = await db.scalar(select(PersonalBinding))
                await restrict_binding(db, user=await db.get(User, binding.user_id), binding_id=binding.id,
                                       actor_id=seed["admin"].id, state="suspended", reason="Test loss")
                await db.commit()

        asyncio.run(suspend())
        assert client.post(BASE + "/sync/batches", headers=headers,
                           json={"batch_id": str(uuid4()), "items": [item]}).status_code == 401
        admin = auth_headers(client)
        recovery_body = dict(employee_id=enrolled_employee["employee_id"], assignment_id=duty,
                             identity_check="employee_badge", identity_verified=True, evidence="Test witness statement",
                             event_type="check_in", event_time=data["device_timestamp"], reason="Test lost device",
                             idempotency_key=str(uuid4()), recovered_capture=item)
        response = client.post(BASE + "/emergencies", headers=admin, json=recovery_body)
        assert response.status_code == 201, response.text
        recovery_body["idempotency_key"] = str(uuid4())
        assert client.post(BASE + "/emergencies", headers=admin, json=recovery_body).status_code == 409
        return
    from app.attendance.services import sync_service
    from app.biometrics.services import biometric_verification
    delayed = datetime.now(timezone.utc) + timedelta(hours=2)
    monkeypatch.setattr(sync_service, "utcnow", lambda: delayed + timedelta(hours=24))
    assert sync(item)["rejection_reason"] == "stale_offline_event"
    monkeypatch.setattr(sync_service, "utcnow", lambda: delayed)
    monkeypatch.setattr(biometric_verification, "utcnow", lambda: delayed)
    batch_id = str(uuid4())
    # The second and third items must observe the first savepoint while
    # another request contends for the very same employee lock.
    altered = signed(longitude=0)

    def replay(body):
        return client.post(BASE + "/sync/batches", headers=headers,
                           json={"batch_id": batch_id, "items": [body, body, altered]})
    from app.attendance.services import attendance_engine
    from app.core.exceptions import StorageUnavailableError

    async def unavailable(*args, **kwargs):
        raise StorageUnavailableError("Synthetic storage failure")

    with monkeypatch.context() as temporary:
        temporary.setattr(attendance_engine, "create_attendance_evidence", unavailable)
        assert replay(item).status_code == 503
    assert client.get(BASE + "/sync/batches/" + batch_id, headers=headers).status_code == 404
    with ThreadPoolExecutor(max_workers=2) as pool:
        received, concurrent = pool.map(replay, [item, item])
    assert received.status_code == concurrent.status_code == 200
    assert concurrent.json() == received.json()
    first, second, third = received.json()["results"]
    assert first["status"] == "pending_review"
    assert second["status"] == "duplicate"
    assert second["attendance_id"] == first["attendance_id"]
    assert third["status"] == "rejected" and third["rejection_reason"] == "altered_event"
    assert first["event_id"] == second["event_id"]
    assert third["event_id"] is None  # Altered grant is rejected before event lookup.
    queue = client.get(BASE + "/sync/queue", headers=auth_headers(client)).json()
    assert queue["total"] == 1 and queue["items"][0]["state"] == "review"
    assert "_request_digest" not in received.text
    assert replay(item).json() == received.json()
    assert replay(signed(longitude=0)).status_code == 409
    assert sync(item)["status"] == "duplicate"
    devices = client.get("/api/v1/admin/devices?view=active", headers=auth_headers(client))
    assert devices.status_code == 200
    assert any(row["last_sync_at"] for row in devices.json()["items"])
    assert sync(signed(longitude=0))["rejection_reason"] == "altered_event"


def test_emergency_requires_independent_review(client, seed, employee):
    now = datetime.now(timezone.utc)

    payload = dict(employee_id=employee["employee_id"], assignment_id=asyncio.run(roster(seed, employee, now)),
                   identity_check="employee_badge", identity_verified=True, evidence="Test witness statement",
                   event_type="check_in", event_time=(now - timedelta(minutes=10)).isoformat(),
                   reason="Phone lost", idempotency_key=str(uuid4()))
    admin = auth_headers(client)
    hr = secondary_headers(client, seed, email="reviewer@primary.example.com", roles=["hr_admin"])
    endpoint = BASE + "/emergencies"
    assert client.post(endpoint, json=payload, headers=employee["headers"]).status_code == 403
    assert client.post(endpoint, json={**payload, "identity_verified": False}, headers=admin).status_code == 422
    candidates = client.get(endpoint + "/assignments", headers=admin)
    assert candidates.json()[0]["id"] == payload["assignment_id"]
    for action in ("check_in", "check_out"):
        if action == "check_out":
            payload.update(event_type=action, event_time=now.isoformat(), idempotency_key=str(uuid4()))
        resp = client.post(endpoint, json=payload, headers=admin)
        assert resp.status_code == 201, resp.text
        assert client.post(endpoint, json=payload, headers=admin).json() == resp.json()
        record = BASE + "/records/" + resp.json()["attendance_id"]
        pending = client.get(BASE + "/approvals/pending", headers=hr).json()["items"][0]
        assert pending["emergency_review"]["evidence"] == payload["evidence"]
        assert not pending["emergency_review"]["submitted_by_me"]
        assert client.get(record + "/emergency", headers=hr).json()["reason"] == "Phone lost"
        assert client.post(record + "/review", headers=admin, json={"decision": "approve"}).status_code == 403
        result = client.post(record + "/review", headers=hr, json={"decision": "approve"})
        assert result.status_code == 200, result.text
        assert result.json()[action + "_status"] == "accepted"
