"""Exercise staging enrollment with synthetic keys and a disposable database."""
import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import DeviceChallenge, DeviceNotice, Employee, Office, Organization, SecurityProfile
from tests.conftest import engine
from tests.test_device_migration import cohort, old  # noqa: F401
from tests.test_device_proofs import LOGIN, REFRESH, sign
from tests.test_device_replacements import ME, Phone
from tests.test_web_security import account  # noqa: F401


@pytest.mark.parametrize("model", [Office, Organization])
def test_closed_site_cannot_complete_enrollment(client, seed, old, cohort, model):
    offices, office = cohort
    offices[office] = datetime.now(UTC)
    payload = dict(old.credentials, installation=old.device)
    challenge = client.post(LOGIN, json=payload).json()

    async def close():
        async with AsyncSession(engine) as db:
            target = office if model is Office else seed["org"].id
            await db.execute(update(model).where(model.id == target).values(status="inactive"))
            await db.commit()
    asyncio.run(close())
    proof = dict(old.device, proof=sign(old.key, challenge))
    assert client.post(LOGIN, json=dict(old.credentials, installation=proof)).status_code == 403
    assert client.post(LOGIN, json=payload).status_code == 403


def test_expired_challenge_and_revoked_phone_cannot_replay(client, old, cohort):
    offices, office = cohort
    offices[office] = datetime.now(UTC)
    challenge = client.post(LOGIN, json=dict(old.credentials, installation=old.device)).json()

    async def expire():
        async with AsyncSession(engine) as db:
            await db.execute(update(DeviceChallenge).where(DeviceChallenge.id == UUID(challenge["challenge_id"]))
                             .values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
            await db.commit()
    asyncio.run(expire())
    proof = dict(old.device, proof=sign(old.key, challenge))
    assert client.post(LOGIN, json=dict(old.credentials, installation=proof)).status_code == 409
    tokens = old.login().json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    refresh = dict(refresh_token=tokens["refresh_token"], installation=old.device)
    pending = client.post(REFRESH, json=refresh).json()
    replacement = Phone(client)
    request = replacement.login("transfer").json()
    path = "/api/v1/devices/registrations/" + request["request_id"] + "/transfer"
    approval = client.post(path, headers=headers, json=old.device).json()
    signed = dict(old.device, proof=sign(old.key, approval))
    assert client.post(path, headers=headers, json=signed).json()["state"] == "approved"
    assert client.get(ME, headers=replacement.headers()).json()["state"] == "active"
    assert client.get(ME, headers=headers).status_code == 401
    refresh["installation"] = dict(old.device, proof=sign(old.key, pending))
    assert client.post(REFRESH, json=refresh).status_code == 401
    assert client.post(path, headers=headers, json=signed).status_code == 401
    assert old.login().status_code == 403


def test_staging_recovery_with_web_passkey(client, seed, old, cohort, monkeypatch, account):
    from app.core.config import get_settings
    from tests.test_web_security import web_account

    offices, office = cohort
    offices[office] = datetime.now(UTC)
    _, browser, issue = web_account(account)
    admin = {"Authorization": "Bearer " + issue(browser)["access_token"]}
    monkeypatch.setattr(get_settings(), "device_notifications_enabled", True)
    assert old.login().status_code == 403

    async def contact():
        async with AsyncSession(engine) as db:
            uid = await db.scalar(select(Employee.user_id).where(Employee.email == old.credentials["email"]))
            db.add(SecurityProfile(user_id=uid, organization_id=seed["org"].id,
                                   verified_email="pilot@example.test"))
            await db.commit()
            return uid
    uid = asyncio.run(contact())
    original = old.login().json()
    new = Phone(client)
    item = new.login("lost").json()
    assert item["kind"] == "recovery" and "access_token" not in item
    path = f"/api/v1/admin/device-requests/{item['request_id']}/decision"
    decision = {"approve": True, "reason": "Synthetic independent identity check"}
    offices.clear()
    assert client.post(path, headers=admin, json=decision).status_code == 403
    offices[office] = datetime.now(UTC)
    assert client.post(path, headers=admin, json=decision).status_code == 200
    assert Phone(client).login().status_code == 403
    assert client.get(ME, headers=new.headers()).json()["state"] == "active"
    assert client.post(REFRESH, json=dict(refresh_token=original["refresh_token"],
                                          installation=old.device)).status_code == 401
    assert client.get("/api/v1/auth/web/sessions", headers=admin).status_code == 200

    async def notices():
        async with AsyncSession(engine) as db:
            return set(await db.scalars(select(DeviceNotice.action).where(
                DeviceNotice.user_id == uid, DeviceNotice.organization_id == seed["org"].id,
                DeviceNotice.delivered_at.is_(None))))
    assert {"registered", "lost", "replaced"} <= asyncio.run(notices())
