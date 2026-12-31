import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import Employee, RefreshToken, User
from tests.conftest import (ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL, _enroll_active_template,
                            auth_headers, engine, secondary_headers)
from tests.test_device_proofs import LOGIN, installation, sign

BASE = "/api/v1"
ADMIN = BASE + "/admin/devices"
ME = BASE + "/devices/me"


class Phone:
    def __init__(self, client, email=EMPLOYEE_FIXTURE_EMAIL):
        self.client = client
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.device = installation(self.key)
        self.credentials = dict(email=email, password=ADMIN_PASSWORD)

    def login(self, intent=None):
        path = BASE + "/auth/device-replacement" if intent else LOGIN
        data = dict(self.credentials, installation=self.device)
        if intent:
            data["intent"] = intent
        challenge = self.client.post(path, json=data)
        if challenge.status_code != 200:
            return challenge
        data["installation"] = dict(self.device, proof=sign(self.key, challenge.json()))
        return self.client.post(path, json=data)

    def headers(self):
        return {"Authorization": "Bearer " + self.login().json()["access_token"]}


@pytest.fixture
def old(client, enrolled_employee, monkeypatch):
    for flag in ("device_proofs_enabled", "device_registration_enabled", "device_replacement_enabled"):
        monkeypatch.setattr(get_settings(), flag, True)
    return Phone(client)


def test_signed_transfer_and_cooldown(client, old):
    headers = old.headers()
    new = Phone(client)
    item = new.login("transfer").json()
    assert item["kind"] == "transfer" and "access_token" not in item
    assert client.get(ME, headers=headers).json()["requests"] == [item]
    assert new.login("status").json() == item
    assert Phone(client).login("status").status_code == 404
    url = f"{BASE}/devices/registrations/{item['request_id']}/transfer"
    assert new.login().status_code == 403
    assert client.post(url, headers=headers, json=new.device).status_code == 403
    challenge = client.post(url, headers=headers, json=old.device).json()
    proof = dict(old.device, proof=sign(old.key, challenge))
    assert client.post(url, headers=headers, json=proof).json()["state"] == "approved"
    assert client.post(url, headers=headers, json=proof).status_code == 404
    assert Phone(client).login().status_code == 403
    assert new.login("status").json()["state"] == "approved"
    new_headers = new.headers()
    assert client.get(ME, headers=headers).status_code == 401
    assert client.get(ME, headers=new_headers).json()["state"] == "active"
    assert Phone(client).login("transfer").json()["kind"] == "recovery"


def test_lost_recovery_requires_scoped_mfa(client, seed, old):
    admin = auth_headers(client)
    email = "reviewer@example.com"
    secondary_headers(client, seed, email=email, roles=["hr_admin"])
    outside = secondary_headers(client, seed, email="elsewhere@example.com", roles=["hr_admin"],
                                organization_id=seed["other"].id)

    async def enroll():
        async with AsyncSession(engine) as db:
            employee_id = await db.scalar(select(Employee.id).where(Employee.email == email))
        await _enroll_active_template(seed, employee_id)

    asyncio.run(enroll())
    reviewer = Phone(client, email)
    hr = reviewer.headers()
    headers = old.headers()
    assert client.get(ADMIN, headers=headers).status_code == 403
    new = Phone(client)
    item = new.login("lost").json()
    assert item["kind"] == "recovery"
    assert client.get(ME, headers=headers).status_code == 401
    assert new.login().status_code == 403
    assert client.get(ADMIN, headers=outside).json()["items"] == []
    for view in ("pending", "suspended", "active", "shared", "history", "alerts"):
        result = client.get(ADMIN, headers=hr, params={"view": view})
        assert result.status_code == 200 and "fingerprint" not in result.text
    url = f"{BASE}/admin/device-requests/{item['request_id']}/decision"
    payload = {"reason": "Identity checked", "approve": True}
    assert client.post(url, headers=outside, json=payload).status_code == 404
    assert client.post(url, headers=admin, json=payload).status_code == 403
    assert new.login("status").json()["state"] == "pending"
    assert client.get(ADMIN, headers=hr).json()["items"][0]["identity_verified"] is True
    assert client.post(url, headers=hr, json=dict(payload, reason="   ")).status_code == 422
    async def expire_mfa():
        async with AsyncSession(engine) as db:
            await db.execute(update(RefreshToken).where(
                RefreshToken.user_id == select(User.id).where(User.email == email).scalar_subquery()
            ).values(mfa_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
            await db.commit()

    asyncio.run(expire_mfa())
    assert client.post(url, headers=hr, json=payload).status_code == 403
    hr = reviewer.headers()
    assert client.post(url, headers=hr, json=payload).status_code == 200
    assert client.post(url, headers=hr, json=payload).status_code == 409
    assert client.get(ME, headers=new.headers()).json()["state"] == "active"
    assert old.login().status_code == 403
    history = ADMIN + "?view=decisions"
    decision, = client.get(history, headers=hr).json()["items"]
    assert decision["state"] == "redeemed" and decision["reason"] == payload["reason"]
    assert client.get(history, headers=outside).json()["items"] == []
    own = Phone(client, email).login("recovery").json()
    own_url = f"{BASE}/admin/device-requests/{own['request_id']}/decision"
    assert client.post(own_url, headers=hr, json=payload).status_code == 403

    another = Phone(client)
    request = another.login("recovery").json()
    deny = f"{BASE}/admin/device-requests/{request['request_id']}/decision"
    assert client.post(deny, headers=hr, json=dict(payload, approve=False)).status_code == 200
    assert another.login("status").json()["state"] == "denied"
    assert another.login().status_code == 403
    assert client.post(ME + "/lost", headers=new.headers(), json={"reason": "Lost phone"}).status_code == 200
    suspended = client.get(ADMIN + "?view=suspended", headers=hr).json()["items"][0]
    revoke = f"{ADMIN}/{suspended['id']}/revoke"
    assert client.post(revoke, headers=hr, json={"reason": "Lost phone"}).status_code == 200
    assert client.get(ADMIN + "?view=suspended", headers=hr).json()["items"] == []


def test_admin_suspension_cancels_transfer(client, old):
    headers = old.headers()
    new = Phone(client)
    new.login("transfer")
    admin = auth_headers(client)
    binding = client.get(ADMIN + "?view=active", headers=admin).json()["items"][0]
    reason = {"reason": "Lost phone"}
    url = f"{ADMIN}/{binding['id']}"
    assert client.post(url + "/revoke", headers=admin, json=reason).status_code == 403
    assert client.post(url + "/suspend", headers=admin, json=reason).status_code == 200
    assert client.get(ME, headers=headers).status_code == 401
    assert client.get(ADMIN, headers=admin).json()["items"] == []
    assert new.login("status").json()["state"] == "cancelled"
    assert new.login().status_code == 403


def test_supervisor_only_sees_direct_reports(client, old, seed):
    old.headers()
    email = "manager@example.com"
    supervisor = secondary_headers(client, seed, email=email, roles=["supervisor"])
    assert client.get(ADMIN, headers=supervisor).status_code == 403
    active = ADMIN + "?view=active"
    assert client.get(active, headers=supervisor).json()["items"] == []

    async def assign_manager():
        async with AsyncSession(engine) as db:
            manager = await db.scalar(select(Employee.id).where(Employee.email == email))
            await db.execute(update(Employee).where(Employee.email == EMPLOYEE_FIXTURE_EMAIL)
                             .values(manager_id=manager))
            await db.commit()

    asyncio.run(assign_manager())
    listing = client.get(active, headers=supervisor).json()
    assert not listing["fresh_mfa"]
    row, = listing["items"]
    assert row["state"] == "active" and "model" not in row
    assert client.post(f"{ADMIN}/{row['id']}/suspend", headers=supervisor,
                       json={"reason": "Reported lost"}).status_code == 403


def test_supervisor_referral_is_scoped_and_does_not_change_access(client, seed, old, enrolled_employee):
    from uuid import UUID
    from app.models.entities import AuditLog, EmployeeOffice, Office, PersonalBinding
    old.device.update(model="Test Mobile", os_version="Android 16", app_version="1.2.3")
    old.headers()
    old.device["app_version"] = "1.2.4"
    owner = old.headers()
    manager_email = "device-manager@example.com"
    manager = secondary_headers(client, seed, email=manager_email, roles=["supervisor"])
    outside = secondary_headers(client, seed, email="device-other@example.com", roles=["hr_admin"],
                                organization_id=seed["other"].id)
    hr = secondary_headers(client, seed, email="device-hr@example.com", roles=["hr_admin"])
    office = secondary_headers(client, seed, email="device-office@example.com", roles=["office_admin"],
                               office_id=enrolled_employee["office_id"])
    active = ADMIN + "?view=active"
    row, = client.get(active, headers=hr).json()["items"]
    assert row["app_version"] == "1.2.4"
    assert row["model"] == "Test Mobile" and row["office"] == "Attendance Office"
    assert row["last_seen_at"] and row["date"] and row["last_sync_at"] is None
    assert "account_apk_risk" in row
    assert not ({"fingerprint", "public_key", "installation_hash", "imei", "serial", "mac"} & row.keys())
    binding = UUID(row["id"])
    url = f"{BASE}/admin/device-referrals/{binding}"
    body = {"reason": "Perangkat hilang saat patroli"}

    async def assign(correct):
        async with AsyncSession(engine) as db:
            manager_id = await db.scalar(select(Employee.id).where(Employee.email == manager_email))
            if not correct:
                other = Office(organization_id=seed["org"].id, name="Another office", code="DEV-2",
                               latitude=0, longitude=0, timezone="UTC", status="active")
                db.add(other)
                await db.flush()
                db.add(EmployeeOffice(employee_id=manager_id, office_id=other.id,
                                      organization_id=seed["org"].id, is_primary=True))
                await db.execute(update(Employee).where(Employee.email == EMPLOYEE_FIXTURE_EMAIL)
                                 .values(manager_id=manager_id))
            else:
                await db.execute(update(EmployeeOffice).where(EmployeeOffice.employee_id == manager_id)
                                 .values(office_id=UUID(str(enrolled_employee["office_id"]))))
            await db.commit()

    async def snapshot():
        async with AsyncSession(engine) as db:
            device = await db.get(PersonalBinding, binding)
            logs = list(await db.scalars(select(AuditLog.id).where(AuditLog.resource_id == binding)))
            return device.state, device.reason, device.suspended_at, device.ended_at, len(logs)

    before = asyncio.run(snapshot())
    for view in ("active", "suspended", "decisions", "referrals", "notices", "apk", "history"):
        assert client.get(ADMIN + "?view=" + view, headers=outside).json()["items"] == []
        assert client.get(ADMIN + "?view=" + view, headers=office).status_code == 403
    for action in ("suspend", "revoke"):
        for actor, status in ((outside, 404), (office, 403), (manager, 403)):
            assert client.post(f"{ADMIN}/{binding}/{action}", headers=actor, json=body).status_code == status
    assert client.post(url, headers=owner, json=body).status_code == 403
    assert client.post(url, headers=manager, json=body).status_code == 404
    asyncio.run(assign(False))
    assert client.get(active, headers=manager).json()["items"] == []
    assert client.post(url, headers=manager, json=body).status_code == 404
    assert asyncio.run(snapshot()) == before
    asyncio.run(assign(True))
    assert client.get(active, headers=manager).json()["items"][0]["referred"] is False
    assert client.post(url, headers=manager, json={"reason": "  "}).status_code == 422
    assert client.post(url, headers=manager, json=body).status_code == 201
    assert client.post(url, headers=manager, json=body).status_code == 409
    assert asyncio.run(snapshot()) == (*before[:-1], before[-1] + 1)
    assert client.get(ME, headers=owner).json()["state"] == "active"
    assert "referral_reason" not in client.get(active, headers=manager).text
    reports = ADMIN + "?view=referrals"
    assert client.get(reports, headers=manager).status_code == 403
    assert client.get(reports, headers=outside).json()["items"] == []
    assert client.get(reports, headers=hr).json()["items"][0]["referral_reason"] == body["reason"]
    assert client.post(f"{ADMIN}/{binding}/suspend", headers=hr, json=body).status_code == 200
    assert client.post(f"{ADMIN}/{binding}/suspend", headers=hr, json=body).status_code == 409
    assert client.get(ME, headers=owner).status_code == 401
    # An out-of-scope account must stay protected even if the HR reviewer knows the binding ID.
    async def promote():
        from app.models.entities import UserRole
        async with AsyncSession(engine) as db:
            device = await db.get(PersonalBinding, binding)
            db.add(UserRole(user_id=device.user_id, role_id=seed["roles"]["super_admin"].id))
            await db.commit()
    asyncio.run(promote())
    assert client.get(reports, headers=hr).json()["items"] == []
    assert client.post(f"{ADMIN}/{binding}/revoke", headers=hr, json=body).status_code == 404


def test_recovery_checks_identity_evidence_and_reporter(client, seed, old):
    from uuid import UUID
    from app.models.entities import AuditLog, BiometricVerificationAttempt, DeviceReplacement

    old.headers()
    email = "hr-check@example.com"
    secondary_headers(client, seed, email=email, roles=["hr_admin"])

    async def prepare():
        async with AsyncSession(engine) as db:
            reviewer = await db.scalar(select(Employee).where(Employee.email == email))
            key, actor = reviewer.id, reviewer.user_id
        await _enroll_active_template(seed, key)
        return actor

    actor = asyncio.run(prepare())
    hr = Phone(client, email).headers()
    new = Phone(client)
    request = new.login("recovery").json()
    rid = UUID(request["request_id"])
    path = f"{BASE}/admin/device-requests/{rid}/decision"
    payload = {"approve": True, "reason": "Checked identity"}

    async def evidence(valid):
        async with AsyncSession(engine) as db:
            item = await db.get(DeviceReplacement, rid)
            assert item.state == "pending" and not item.decided_by
            attempt = await db.get(BiometricVerificationAttempt, item.verification_id)
            attempt.verification_status = "verified" if valid else "rejected"
            if valid:
                db.add(AuditLog(organization_id=item.organization_id, actor_id=actor, resource_id=item.prior_id,
                                action="device.recovery_referred", resource_type="personal_binding"))
            await db.commit()

    asyncio.run(evidence(False))
    assert not client.get(ADMIN, headers=hr).json()["items"][0]["identity_verified"]
    response = client.post(path, headers=hr, json=payload)
    assert response.status_code == 409 and "identity_evidence_required" in response.text
    asyncio.run(evidence(True))
    assert not client.get(ADMIN, headers=hr).json()["items"][0]["independent"]
    assert client.post(path, headers=hr, json=payload).status_code == 403
    assert new.login("status").json()["state"] == "pending"
