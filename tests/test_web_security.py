import asyncio
import hashlib
import json
import secrets
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from fido2.cose import ES256
from fido2.utils import websafe_encode
from fido2.webauthn import AttestationObject, AttestedCredentialData, AuthenticatorData
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import SecurityProfile
from tests.conftest import engine

AUTH = "/api/v1/auth/"
ORIGIN = "https://portal.example.test"


class Authenticator:
    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.credential = AttestedCredentialData.create(
            bytes(16), secrets.token_bytes(32), ES256.from_cryptography_key(self.key.public_key()))

    def respond(self, prompt, *, origin=ORIGIN, verified=True):
        create = prompt["action"] == "register"
        options = prompt["options"]
        data = json.dumps({"type": "webauthn.create" if create else "webauthn.get",
                           "challenge": options["challenge"], "origin": origin}).encode()
        flags = 1 | (4 if verified else 0) | (64 if create else 0)
        auth = AuthenticatorData.create(hashlib.sha256(b"portal.example.test").digest(), flags, 0,
                                       self.credential if create else b"")
        response = {"clientDataJSON": websafe_encode(data)}
        if create:
            response["attestationObject"] = websafe_encode(AttestationObject.create("none", auth, {}))
        else:
            signature = self.key.sign(auth + hashlib.sha256(data).digest(), ec.ECDSA(hashes.SHA256()))
            response.update(authenticatorData=websafe_encode(auth), signature=websafe_encode(signature))
        identifier = websafe_encode(self.credential.credential_id)
        return {"challenge_id": prompt["challenge_id"], "credential": {
            "type": "public-key", "id": identifier, "rawId": identifier, "response": response}}


@pytest.fixture
def account(client, seed, monkeypatch):
    settings = get_settings()
    code = secrets.token_urlsafe(32)
    bff = secrets.token_urlsafe(32)
    monkeypatch.setattr(settings, "web_mfa_enabled", True)
    monkeypatch.setattr(settings, "web_mfa_origin", ORIGIN)
    monkeypatch.setattr(settings, "device_web_bff_key", bff)
    user = seed["admin"]

    async def prepare():
        async with AsyncSession(engine) as db:
            db.add(SecurityProfile(user_id=user.id, organization_id=user.organization_id,
                verified_email="verified@example.test", enrollment_hash=hash_token(code),
                enrollment_until=datetime.now(timezone.utc) + timedelta(minutes=10)))
            await db.commit()
    asyncio.run(prepare())
    body = dict(email=user.email, password=seed["admin_password"], device_id=str(uuid4()))

    def login(**kwargs):
        return client.post(AUTH + "login", json={**body, **kwargs}, headers={"X-Device-BFF-Key": bff})
    return login, code, body


def test_web_login_and_replay(client, account):
    login, code, body = account
    key = Authenticator()
    assert client.post(AUTH + "login", json=body).status_code == 403
    assert login().json()["action"] == "onboarding"
    assert login(onboarding_code="wrong").status_code == 403
    challenge = login(onboarding_code=code).json()
    assert challenge["action"] == "register"
    proof = key.respond(challenge)
    assert login(onboarding_code=code, proof=proof).json()["action"] == "registered"
    assert login(onboarding_code=code, proof=proof).status_code == 409
    for kwargs in ({"origin": "https://other.example.test"}, {"verified": False}):
        bad = key.respond(login().json(), **kwargs)
        assert login(proof=bad).status_code == 403
        assert login(proof=bad).status_code == 409
    proof = key.respond(login().json())
    assert login(device_id=str(uuid4()), proof=proof).status_code == 409
    tokens = login(proof=proof).json()
    assert login(proof=proof).status_code == 409
    refresh = dict(refresh_token=tokens["refresh_token"])
    assert client.post(AUTH + "refresh", json=refresh).status_code == 401
    tokens = client.post(AUTH + "refresh", json=dict(refresh, device_id=body["device_id"])).json()
    assert client.get(AUTH + "me", headers={"Authorization": "Bearer " + tokens["access_token"]}).status_code == 200


def test_browser_sessions_and_step_up(client, account):
    login, code, body = account
    key = Authenticator()
    login(onboarding_code=code, proof=key.respond(login(onboarding_code=code).json()))

    def headers(browser):
        tokens = login(device_id=browser, proof=key.respond(login(device_id=browser).json())).json()
        return {"Authorization": "Bearer " + tokens["access_token"]}

    a, b = headers(body["device_id"]), headers(str(uuid4()))
    web = AUTH + "web/"
    assert client.post(web + "trust", headers=a, json={"label": "Office"}).status_code == 200
    challenge = client.post(web + "step-up", headers=a, json={}).json()
    proof = key.respond(challenge)
    assert client.post(web + "step-up", headers=b, json={"proof": proof}).status_code == 409
    assert client.post(web + "step-up", headers=a, json={"proof": proof}).json()["verified"]
    browsers = client.get(web + "sessions", headers=b).json()
    remote = next(row for row in browsers if not row["current"])
    assert remote["label"] == "Office" and "browser_hash" not in remote
    assert client.delete(web + "browsers/" + remote["id"], headers=b).status_code == 204
    assert client.get(AUTH + "me", headers=a).status_code == 401
    assert client.get(AUTH + "me", headers=b).status_code == 200


def test_notices_are_atomic_deduplicated_and_retried(account, seed, monkeypatch):
    from sqlalchemy import func, select
    from app.models.entities import DeviceNotice
    from app.services.device_notices import dispatch_one, queue_notice
    monkeypatch.setattr(get_settings(), "device_notifications_enabled", True)
    user = seed["admin"]
    event = uuid4()
    recipients = []

    def send(address, notice):
        recipients.append(address)
        if len(recipients) == 1:
            raise OSError("simulated outage")

    async def check():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await queue_notice(db, user.organization_id, user.id, event, "registered")
            await db.rollback()
            assert not await dispatch_one(db, send)
            for _ in range(2):
                await queue_notice(db, user.organization_id, user.id, event, "registered")
            await db.commit()
            assert await db.scalar(select(func.count()).select_from(DeviceNotice)) == 1
            assert await dispatch_one(db, send)
            assert not await dispatch_one(db, send)
            row = await db.scalar(select(DeviceNotice))
            assert row.attempts == 1 and not row.delivered_at
            row.due_at = datetime.now(timezone.utc) - timedelta(seconds=1)
            await db.commit()
            assert await dispatch_one(db, send)
            assert row.delivered_at and not await dispatch_one(db, send)
    asyncio.run(check())
    assert recipients == ["verified@example.test"] * 2


def test_device_enrollment_queues_verified_channel_only(client, seed, enrolled_employee, monkeypatch):
    from sqlalchemy import select
    from app.models.entities import User
    from tests.test_device_replacements import Phone
    settings = get_settings()
    for flag in ("device_notifications_enabled", "device_proofs_enabled", "device_registration_enabled"):
        monkeypatch.setattr(settings, flag, True)
    phone = Phone(client)
    assert phone.login().status_code == 403

    async def channel():
        async with AsyncSession(engine) as db:
            owner = await db.scalar(select(User).where(User.email == phone.credentials["email"]))
            db.add(SecurityProfile(user_id=owner.id, organization_id=owner.organization_id,
                                   verified_email="verified@example.test"))
            await db.commit()
    asyncio.run(channel())
    assert phone.login().status_code == 200
    from tests.conftest import auth_headers
    notices = client.get("/api/v1/admin/devices?view=notices", headers=auth_headers(client))
    assert {row["state"] for row in notices.json()["items"]} == {"register", "registered"}
    assert "verified@example.test" not in notices.text


def test_refresh_cannot_extend_step_up_and_remote_logout_ends_access(client, account, monkeypatch):
    from sqlalchemy import update
    from app.models.entities import RefreshToken

    login, code, body = account
    key = Authenticator()
    login(onboarding_code=code, proof=key.respond(login(onboarding_code=code).json()))
    tokens = login(proof=key.respond(login().json())).json()
    monkeypatch.setattr(get_settings(), "web_mfa_enabled", False)
    assert login().json()["action"] == "authenticate"

    async def expire():
        async with AsyncSession(engine) as db:
            await db.execute(update(RefreshToken).where(RefreshToken.audience == "web").values(
                mfa_at=datetime.now(timezone.utc) - timedelta(minutes=6)))
            await db.commit()
    asyncio.run(expire())
    refreshed = client.post(AUTH + "refresh", json={
        "refresh_token": tokens["refresh_token"], "device_id": body["device_id"],
    }).json()
    headers = {"Authorization": "Bearer " + refreshed["access_token"]}
    url = "/api/v1/admin/devices"
    assert client.get(url, headers=headers).json()["fresh_mfa"] is False
    web = AUTH + "web/"
    assert client.post(web + "trust", headers=headers, json={"label": "Office"}).status_code == 403
    prompt = client.post(web + "step-up", headers=headers, json={}).json()
    assert client.post(web + "step-up", headers=headers, json={"proof": key.respond(prompt)}).status_code == 200
    assert client.get(url, headers=headers).json()["fresh_mfa"] is True
    session = client.get(web + "sessions", headers=headers).json()[0]["sessions"][0]
    assert client.delete(web + "sessions/" + session["id"], headers=headers).status_code == 204
    assert client.get(AUTH + "me", headers=headers).status_code == 401
