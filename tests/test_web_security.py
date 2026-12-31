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

    def respond(self, prompt, *, origin=ORIGIN, verified=True, rp_id="portal.example.test"):
        create = prompt["action"] == "register"
        options = prompt["options"]
        data = json.dumps({"type": "webauthn.create" if create else "webauthn.get",
                           "challenge": options["challenge"], "origin": origin}).encode()
        flags = 1 | (4 if verified else 0) | (64 if create else 0)
        auth = AuthenticatorData.create(hashlib.sha256(rp_id.encode()).digest(), flags, 0,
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


def test_super_admin_recovery_forces_new_passkey(client, account):
    login, code, _ = account
    assert not login().json()["allow_totp"]
    assert login(onboarding_code=code, use_totp=True).status_code == 403
    key = Authenticator()
    proof = key.respond(login(onboarding_code=code).json())
    result = login(onboarding_code=code, proof=proof).json()
    backup = result["recovery_codes"][0]
    tokens = login(proof=key.respond(login().json())).json()
    recovery = login(recovery_code=backup).json()
    assert recovery["action"] == "recovered" and "access_token" not in recovery
    assert login(recovery_code=backup).status_code == 403
    assert client.get(AUTH + "me", headers={"Authorization": "Bearer " + tokens["access_token"]}).status_code == 401
    assert login(onboarding_code=recovery["ticket"]).json()["action"] == "register"


def set_role(seed, name):
    from sqlalchemy import update
    from app.models.entities import UserRole

    async def change():
        async with AsyncSession(engine) as db:
            await db.execute(update(UserRole).where(UserRole.user_id == seed["admin"].id)
                             .values(role_id=seed["roles"][name].id,
                                     organization_id=None if name == "super_admin" else seed["org"].id))
            await db.commit()
    asyncio.run(change())


def test_web_roles_and_mobile_separation(client, account, seed, monkeypatch):
    login, _, body = account
    for role in seed["roles"]:
        set_role(seed, role)
        result = login()
        if role == "employee":
            assert result.status_code == 403
        else:
            assert result.json()["action"] == "onboarding"
            assert result.json()["allow_totp"] == (role != "super_admin")
    monkeypatch.setattr(get_settings(), "device_binding_required", True)
    mobile = client.post(AUTH + "login", json={**body, "device_platform": "android"}).json()
    headers = {"Authorization": "Bearer " + mobile["access_token"]}
    assert client.get(AUTH + "me", headers=headers).status_code == 200
    assert client.get("/api/v1/reports/attendance/export", headers=headers).status_code == 403
    assert client.post(AUTH + "refresh", json={"device_id": body["device_id"],
                       "refresh_token": mobile["refresh_token"]}).status_code == 200


def test_client_authenticator_and_export(client, account, seed):
    import base64
    import time
    from cryptography.hazmat.primitives.twofactor.totp import TOTP
    set_role(seed, "client_viewer")
    login, code, _ = account
    setup = login(onboarding_code=code, use_totp=True).json()
    totp = TOTP(base64.b32decode(setup["setup_key"]), 6, hashes.SHA1(), 30)
    now = int(time.time())
    otp = totp.generate(now - 30).decode()
    assert login(onboarding_code=code, use_totp=True, otp=otp).json()["action"] == "registered"
    assert login(otp=otp).status_code == 403
    assert login().json()["setup_key"] is None
    tokens = login(otp=totp.generate(now).decode()).json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    path = "/api/v1/reports/attendance/export"
    assert client.get(path, headers=headers).json()["detail"] == "fresh_mfa_required"
    proof = dict(otp=totp.generate(now + 30).decode(), export_request=True)
    assert client.post(AUTH + "web/step-up", json=proof, headers=headers).json()["verified"]
    # No contract in this fixture. Step-up cannot grant access to another tenant.
    response = client.get(path, headers=headers)
    assert "fresh_mfa_required" not in response.text
    assert client.get(path, headers=headers).json()["detail"] == "fresh_mfa_required"


def test_first_admin_operator_setup(client, seed, monkeypatch, capsys):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from scripts import provision_security

    settings = get_settings()
    monkeypatch.setattr(settings, "web_mfa_enabled", True)
    monkeypatch.setattr(settings, "web_mfa_origin", ORIGIN)
    monkeypatch.setattr(settings, "device_web_bff_key", secrets.token_urlsafe(32))
    monkeypatch.setattr(provision_security, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    monkeypatch.setattr("builtins.input", lambda _: "YA")
    monkeypatch.setattr(provision_security, "getpass", lambda _: seed["admin"].email)
    body = dict(email=seed["admin"].email, password=seed["admin_password"], device_id=str(uuid4()))

    def login(**extra):
        return client.post(AUTH + "login", json={**body, **extra},
                           headers={"X-Device-BFF-Key": settings.device_web_bff_key}).json()

    assert login()["action"] == "onboarding"
    asyncio.run(provision_security.interactive())
    ticket = capsys.readouterr().out.strip().split()[-1]
    key = Authenticator()
    proof = key.respond(login(onboarding_code=ticket))
    assert login(onboarding_code=ticket, proof=proof)["action"] == "registered"
    assert "access_token" in login(proof=key.respond(login()))
    with pytest.raises(SystemExit):
        asyncio.run(provision_security.interactive())


def test_portal_link_preserves_original_key(account, seed, monkeypatch):
    from sqlalchemy.ext.asyncio import async_sessionmaker
    from scripts import provision_security
    extra = "https://additional.example.test"
    monkeypatch.setattr(get_settings(), "web_mfa_extra_origin", extra)
    monkeypatch.setattr(provision_security, "AsyncSessionLocal", async_sessionmaker(engine, expire_on_commit=False))
    login, code, _ = account
    original = Authenticator()
    proof = original.respond(login(onboarding_code=code).json())
    assert login(onboarding_code=code, proof=proof).json()["action"] == "registered"
    assert login(web_origin="https://other.example.test").status_code == 403
    assert login(web_origin=extra).json()["action"] == "onboarding"
    assert login(web_origin=extra, onboarding_code=code).status_code == 403
    ticket = secrets.token_urlsafe(32)
    user = seed["admin"]
    asyncio.run(provision_security.provision(user.organization_id, user.id, "verified@example.test", ticket, extra))
    args = dict(web_origin=extra, onboarding_code=ticket)
    prompt = login(**args).json()
    assert prompt["options"]["rp"]["id"] == "additional.example.test"
    second = Authenticator()
    proof = second.respond(prompt, origin=extra, rp_id="additional.example.test")
    assert login(**args, proof=proof).json()["action"] == "linked"
    challenge = login(web_origin=extra).json()
    proof = second.respond(challenge, origin=extra, rp_id="additional.example.test")
    assert login(proof=proof).status_code == 409
    assert "access_token" in login(web_origin=extra, proof=proof).json()
    assert "access_token" in login(proof=original.respond(login().json())).json()


def test_hr_mfa_management(client, account, seed):
    from sqlalchemy import select
    from app.models.entities import AuditLog, User, UserRole

    set_role(seed, "hr_admin")
    login, code, _ = account
    key = Authenticator()
    login(onboarding_code=code, proof=key.respond(login(onboarding_code=code).json()))
    tokens = login(proof=key.respond(login().json())).json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}

    async def create_targets():
        async with AsyncSession(engine) as db:
            ids = []
            for org, role in [("org", "supervisor"), ("other", "supervisor"),
                              ("org", "super_admin"), ("org", "employee")]:
                uid = uuid4()
                ids.append(uid)
                db.add(User(id=uid, organization_id=seed[org].id, email=f"{uid}@example.com",
                            full_name="Test", password_hash=seed["admin"].password_hash))
                await db.flush()
                db.add(UserRole(user_id=uid, role_id=seed["roles"][role].id,
                                organization_id=seed[org].id))
            await db.commit()
            return ids

    uid, other, privileged, employee = asyncio.run(create_targets())
    def path(target):
        return f"/api/v1/admin/users/{target}/mfa"

    url = path(uid)
    data = dict(operation="issue", identity_verified=True, verified_email="verified@example.com", web_origin=ORIGIN)
    for target, expected in [(other, 404), (privileged, 403), (employee, 403), (seed["admin"].id, 403)]:
        assert client.post(path(target), headers=headers, json=data).status_code == expected
    assert client.post(url, headers=headers, json={**data, "identity_verified": False}).status_code == 422

    def issue():
        prompt = client.post(url, headers=headers, json=data).json()
        assert prompt["action"] == "authenticate"
        proof = key.respond(prompt)
        response = client.post(url, headers=headers, json={**data, "proof": proof})
        assert response.status_code == 200
        assert set(response.headers["cache-control"].split(", ")) == {"private", "no-store"}
        assert client.post(url, headers=headers, json={**data, "proof": proof}).status_code == 409
        return response.json()["ticket"]

    first = issue()
    assert client.get(url, headers=headers).json()["status"] == "pending"
    data["operation"] = "reissue"
    assert client.post(url, headers=headers, json={**data, "verified_email": "other@example.com"}).status_code == 409
    second = issue()
    login_args = dict(email=f"{uid}@example.com", device_id=str(uuid4()))
    assert login(**login_args, onboarding_code=first).status_code == 403
    target_key = Authenticator()
    challenge = login(**login_args, onboarding_code=second).json()
    registered = login(**login_args, onboarding_code=second, proof=target_key.respond(challenge)).json()
    session = login(**login_args, proof=target_key.respond(login(**login_args).json())).json()
    assert client.get(url, headers=headers).json()["status"] == "active"
    assert client.post(url, headers=headers, json=data).status_code == 409
    data["operation"] = "reset"
    assert client.post(url, headers=headers, json=data).status_code == 422
    data["reason"] = "Perangkat hilang"
    third = issue()
    assert client.get(AUTH + "me", headers={"Authorization": "Bearer " + session["access_token"]}).status_code == 401
    assert login(**login_args, recovery_code=registered["recovery_codes"][0]).status_code == 403
    assert login(**login_args, onboarding_code=third, use_totp=True).json()["setup_key"]

    async def check_audit():
        async with AsyncSession(engine) as db:
            rows = (await db.scalars(select(AuditLog).where(
                AuditLog.actor_id == seed["admin"].id, AuditLog.resource_id == uid))).all()
            assert {row.action for row in rows} >= {"security.mfa_issue", "security.mfa_reissue", "security.mfa_reset"}
            assert all(ticket not in str(row.after_data) for row in rows for ticket in (first, second, third))
    asyncio.run(check_audit())


def test_hr_mfa_requires_new_authenticator_code(client, account, seed):
    import base64
    import time
    from cryptography.hazmat.primitives.twofactor.totp import TOTP
    from app.models.entities import User, UserRole

    set_role(seed, "hr_admin")
    uid = uuid4()

    async def prepare():
        async with AsyncSession(engine) as db:
            db.add(User(id=uid, organization_id=seed["org"].id, email="target@example.com",
                        full_name="Test", password_hash=seed["admin"].password_hash))
            await db.flush()
            db.add(UserRole(user_id=uid, role_id=seed["roles"]["supervisor"].id,
                            organization_id=seed["org"].id))
            await db.commit()

    asyncio.run(prepare())
    login, code, _ = account
    setup = login(onboarding_code=code, use_totp=True).json()
    totp = TOTP(base64.b32decode(setup["setup_key"]), 6, hashes.SHA1(), 30)
    now = int(time.time())
    login(onboarding_code=code, use_totp=True, otp=totp.generate(now - 30).decode())
    used = totp.generate(now).decode()
    tokens = login(otp=used).json()
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    url = f"/api/v1/admin/users/{uid}/mfa"
    data = dict(operation="issue", identity_verified=True, verified_email="target@example.com", web_origin=ORIGIN)
    assert client.post(url, headers=headers, json=data).json()["action"] == "totp"
    assert client.post(url, headers=headers, json={**data, "otp": used}).status_code == 403
    assert client.get(url, headers=headers).json()["status"] == "inactive"
    fresh = totp.generate(now + 30).decode()
    assert client.post(url, headers=headers, json={**data, "otp": fresh}).json()["action"] == "issued"
    assert client.post(url, headers=headers, json={**data, "operation": "reissue", "otp": fresh}).status_code == 403


def test_super_admin_handover_with_passkey(client, account, seed, monkeypatch):
    from sqlalchemy import select
    from app import bootstrap
    from app.models.entities import User

    login, code, _ = account
    original = Authenticator()
    login(onboarding_code=code, proof=original.respond(login(onboarding_code=code).json()))
    token = login(proof=original.respond(login().json())).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    users = "/api/v1/admin/users"
    email = "second-admin@example.com"
    created = client.post(users, headers=headers, json={
        "full_name": "Second Admin", "email": email, "organization_id": str(seed["org"].id),
        "roles": [{"name": "super_admin"}], "password": seed["admin_password"],
    })
    assert created.status_code == 201, created.text
    target = created.json()
    assert target["employee_id"] is None
    assert target["roles"][0]["name"] == "super_admin"
    assert target["roles"][0]["organization_id"] is None
    mfa = f"{users}/{target['id']}/mfa"
    body = dict(operation="issue", identity_verified=True, verified_email=email, web_origin=ORIGIN)
    prompt = client.post(mfa, headers=headers, json=body).json()
    body["proof"] = original.respond(prompt)
    ticket = client.post(mfa, headers=headers, json=body).json()["ticket"]
    new = dict(email=email, device_id=str(uuid4()))
    assert login(**new).json()["allow_totp"] is False
    key = Authenticator()
    challenge = login(**new, onboarding_code=ticket).json()
    login(**new, onboarding_code=ticket, proof=key.respond(challenge))
    token = login(**new, proof=key.respond(login(**new).json())).json()["access_token"]
    replacement = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/auth/permissions", headers=replacement).json()["is_super_admin"]
    old = f"{users}/{seed['admin'].id}"
    edit = old + "/email"
    updated = {"email": "original-admin@example.com"}
    assert client.patch(edit, headers=headers, json=updated).status_code == 403
    assert client.patch(edit, headers=replacement, json={"email": email}).status_code == 409
    assert client.patch(edit, headers=replacement, json=updated).status_code == 204
    assert client.get(AUTH + "me", headers=headers).status_code == 401
    assert login(**updated).json()["action"] == "authenticate"

    monkeypatch.setattr(get_settings(), "bootstrap_admin_email", seed["admin"].email)
    monkeypatch.setattr(bootstrap, "AsyncSessionLocal", lambda: AsyncSession(engine))

    async def restart():
        await bootstrap.bootstrap()
        async with AsyncSession(engine) as db:
            assert await db.scalar(select(User.id).where(User.email == seed["admin"].email)) is None

    asyncio.run(restart())
    assert client.delete(old, headers=replacement).status_code == 204
    asyncio.run(restart())
    assert client.patch(old + "/status", headers=replacement, json={"is_active": True}).status_code == 404
    assert client.get(users, headers=replacement).json()["total"] == 1
    assert client.delete(f"{users}/{target['id']}", headers=replacement).status_code in (400, 422)


def web_account(account):
    login, code, body = account
    key = Authenticator()
    login(onboarding_code=code, proof=key.respond(login(onboarding_code=code).json()))

    def issue(browser):
        return login(device_id=browser, proof=key.respond(login(device_id=browser).json())).json()
    return key, body["device_id"], issue


def age_session(tokens, **fields):
    from sqlalchemy import update
    from app.models.entities import RefreshToken

    async def change():
        async with AsyncSession(engine) as db:
            await db.execute(update(RefreshToken).where(
                RefreshToken.token_hash == hash_token(tokens["refresh_token"])
            ).values(**fields))
            await db.commit()
    asyncio.run(change())


def test_monitor_is_aggregate_only_until_new_proof(client, account):
    key, browser, issue = web_account(account)
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    web = AUTH + "web/"
    old = key.respond(client.post(web + "step-up", headers=headers, json={}).json())
    assert client.post(web + "monitor", headers=headers).status_code == 204
    age_session(tokens, web_activity_at=datetime.now(timezone.utc) - timedelta(hours=1))
    rotated = client.post(AUTH + "refresh", json=dict(device_id=browser, refresh_token=tokens["refresh_token"])).json()
    headers = {"Authorization": "Bearer " + rotated["access_token"]}
    assert client.get(AUTH + "me", headers=headers).json()["monitor_only"]
    assert client.get(AUTH + "permissions", headers=headers).status_code == 200
    assert client.get(web + "security-center", headers=headers).status_code == 403
    assert set(client.get(web + "monitor", headers=headers).json()) == {
        "generated_at", "hadir_tercatat", "belum_check_in", "kekurangan_personel"}
    assert client.get("/api/v1/admin/dashboard/summary", headers=headers).status_code == 403
    assert client.post(web + "step-up", headers=headers, json={"proof": old}).status_code == 409
    assert client.get(web + "sessions", headers=headers).status_code == 403
    prompt = client.post(web + "step-up", headers=headers, json={}).json()
    assert client.post(web + "step-up", headers=headers, json={"proof": key.respond(prompt)}).status_code == 200
    assert client.get(web + "sessions", headers=headers).status_code == 200


def test_web_idle_absolute_and_global_logout(client, account):
    key, browser, issue = web_account(account)
    web = AUTH + "web/"
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    now = datetime.now(timezone.utc)
    expiry = datetime.fromisoformat(client.get(web + "sessions", headers=headers).json()[0]["sessions"][0]["expires_at"].replace("Z", "+00:00"))
    assert timedelta(hours=11) < expiry - now <= timedelta(hours=12)
    age_session(tokens, web_activity_at=now - timedelta(minutes=29))
    assert client.post(web + "activity", headers=headers).status_code == 204
    rotated = client.post(AUTH + "refresh", json=dict(device_id=browser, refresh_token=tokens["refresh_token"])).json()
    assert datetime.fromisoformat(client.get(web + "sessions", headers=headers).json()[0]["sessions"][0]["expires_at"].replace("Z", "+00:00")) == expiry
    age_session(rotated, web_activity_at=now - timedelta(minutes=30))
    assert client.get(AUTH + "me", headers=headers).status_code == 401
    assert client.post(AUTH + "refresh", json=dict(device_id=browser, refresh_token=rotated["refresh_token"])).status_code == 401
    other = str(uuid4())
    pairs = [(b, issue(b)) for b in (browser, other)]
    assert client.post(web + "logout-all", headers={"Authorization": "Bearer " + pairs[0][1]["access_token"]}).status_code == 204
    for b, t in pairs:
        assert client.get(AUTH + "me", headers={"Authorization": "Bearer " + t["access_token"]}).status_code == 401
        assert client.post(AUTH + "refresh", json=dict(device_id=b, refresh_token=t["refresh_token"])).status_code == 401


def test_web_invalid_grant_ends_session(client, account, seed):
    from sqlalchemy import update
    from app.models.entities import UserRole

    set_role(seed, "hr_admin")
    _, browser, issue = web_account(account)
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert client.get(AUTH + "me", headers=headers).status_code == 200

    async def change(org):
        async with AsyncSession(engine) as db:
            await db.execute(update(UserRole).where(UserRole.user_id == seed["admin"].id)
                             .values(organization_id=org))
            await db.commit()
    for org in (seed["other"].id, None):
        asyncio.run(change(org))
        assert client.get(AUTH + "me", headers=headers).status_code == 401
        assert client.get(AUTH + "web/security-center", headers=headers).status_code == 401
        assert client.post(AUTH + "refresh", json=dict(device_id=browser, refresh_token=tokens["refresh_token"])).status_code == 401


def test_monitor_respects_absolute_expiry(client, account):
    _, browser, issue = web_account(account)
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    assert client.post(AUTH + "web/monitor", headers=headers).status_code == 204
    age_session(tokens, expires_at=datetime.now(timezone.utc) - timedelta(seconds=1))
    assert client.get(AUTH + "web/monitor", headers=headers).status_code == 401
    assert client.post(AUTH + "refresh", json=dict(device_id=browser, refresh_token=tokens["refresh_token"])).status_code == 401


def test_global_logout_includes_mobile_and_preserves_passkey(client, account, monkeypatch):
    monkeypatch.setattr(get_settings(), "device_binding_required", True)
    key, browser, issue = web_account(account)
    web = issue(browser)
    mobile_body = {**account[2], "device_platform": "android", "device_id": str(uuid4())}
    mobile = client.post(AUTH + "login", json=mobile_body).json()
    headers = {"Authorization": "Bearer " + mobile["access_token"]}
    assert client.get(AUTH + "me", headers=headers).status_code == 200
    assert client.post(AUTH + "web/logout-all", headers={
        "Authorization": "Bearer " + web["access_token"]
    }).status_code == 204
    assert client.get(AUTH + "me", headers=headers).status_code == 401
    assert client.post(AUTH + "refresh", json={
        "device_id": mobile_body["device_id"], "refresh_token": mobile["refresh_token"],
    }).status_code == 401
    assert "access_token" in issue(browser)


def test_security_center_limits_and_correlates_events(client, account, seed):
    from sqlalchemy import select, update
    from app.models.entities import AuditLog, UserRole

    set_role(seed, "hr_admin")
    _, browser, issue = web_account(account)
    tokens = issue(browser)
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    path = AUTH + "web/security-center"
    uid, org = seed["admin"].id, seed["org"].id
    first, second, foreign, unrelated, resource = [uuid4() for _ in range(5)]

    async def prepare():
        async with AsyncSession(engine) as db:
            for event, tenant, action in [
                (first, org, "web.proof_rejected"), (second, org, "device.invalid_signature"),
                (foreign, seed["other"].id, "web.proof_rejected"), (unrelated, org, "other.event"),
            ]:
                db.add(AuditLog(id=event, organization_id=tenant, action=action, resource_type="user",
                                resource_id=resource, after_data={"private": "never-show"},
                                ip_address="192.0.2.1", metadata_json={"raw": "never-show"}))
            await db.commit()

    asyncio.run(prepare())
    own = client.get(path, headers=headers).json()
    assert own["roles"] == ["hr_admin"] and own["recovery_available"] and own["can_review"]
    assert str(first) not in str(own)
    response = client.get(path, headers=headers, params={"organization": True, "organization_id": str(seed["other"].id)})
    assert response.status_code == 200 and response.json()["organization_id"] == str(org)
    for hidden in (foreign, unrelated, resource, "never-show", "192.0.2.1", "recovery_hashes"):
        assert str(hidden) not in response.text
    alerts = [row for row in response.json()["events"] if row["warning"]]
    assert {row["id"] for row in alerts} == {str(first), str(second)}
    assert len({row["related"] for row in alerts}) == 1

    async def restrict():
        async with AsyncSession(engine) as db:
            assert await db.scalar(select(AuditLog.id).where(
                AuditLog.actor_id == uid, AuditLog.organization_id == org,
                AuditLog.action == "security.timeline_read"))
            await db.execute(update(UserRole).where(UserRole.user_id == uid)
                             .values(role_id=seed["roles"]["supervisor"].id))
            await db.commit()
    asyncio.run(restrict())
    assert client.get(path, headers=headers, params={"organization": True}).status_code == 403
    assert not client.get(path, headers=headers).json()["can_review"]
    age_session(tokens, web_activity_at=datetime.now(timezone.utc) - timedelta(minutes=31))
    assert client.get(path, headers=headers).status_code == 401
