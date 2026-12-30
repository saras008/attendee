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
