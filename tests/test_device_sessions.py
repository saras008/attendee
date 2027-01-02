"""Run only on a disposable PostgreSQL test database (see tests/conftest.py)."""
import asyncio
import secrets
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError
from app.models.entities import Employee, InstallationKey, PersonalBinding, User
from app.services.personal_bindings import activate_verified_key, restrict_binding, start_session
from tests.conftest import engine


def key(org):
    return InstallationKey(organization_id=org.id, installation_hash=uuid4().hex,
                           fingerprint=uuid4().hex, public_key=b"synthetic",
                           purpose="personal", assurance="software")


async def prepare(seed):
    user = seed["admin"]
    async with AsyncSession(engine, expire_on_commit=False) as db:
        employee = Employee(organization_id=user.organization_id, user_id=user.id,
                            employee_number="TEST", full_name="Test")
        keys = [key(seed["org"]), key(seed["org"]), key(seed["other"])]
        db.add_all([employee, *keys])
        await db.commit()
        return keys


async def activate(db, user, candidate, prior=None):
    return await activate_verified_key(db, user=user, key_id=candidate.id, actor_id=user.id,
                                       expected_binding_id=prior, reason="Test activation")


def test_migrated_sessions_and_legacy_reset(client, seed, monkeypatch):
    user = seed["admin"]
    bff = secrets.token_hex(32)
    settings = get_settings()
    monkeypatch.setattr(settings, "device_web_bff_key", bff)
    monkeypatch.setattr(settings, "device_binding_required", True)
    monkeypatch.setattr(settings, "device_binding_enforce_on_refresh", True)
    login = dict(email=user.email, password=seed["admin_password"], device_id="test-browser", device_platform="web")
    auth = "/api/v1/auth/"

    def headers(token):
        return {"Authorization": f"Bearer {token}"}

    legacy = client.post(auth + "login", json=login).json()
    rotated = client.post(auth + "refresh", json=dict(refresh_token=legacy["refresh_token"],
                                                       device_id=login["device_id"]))
    assert rotated.status_code == 200
    candidate, other, _ = asyncio.run(prepare(seed))

    async def migrate():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            binding = await activate(db, user, candidate)
            tokens = await start_session(db, await db.get(User, user.id), audience="mobile",
                                         binding_id=binding.id)
            await db.commit()
            return binding.id, tokens

    binding_id, tokens = asyncio.run(migrate())
    raw = tokens.refresh_token
    mobile = headers(tokens.access_token)
    assert client.get(auth + "me", headers=mobile).status_code == 200
    assert client.post(auth + "refresh", json={"refresh_token": raw}).status_code == 403
    assert client.get(auth + "me", headers=headers(legacy["access_token"])).status_code == 401
    assert client.post(auth + "login", json=login).status_code == 403
    web = client.post(auth + "login", json=login, headers={"X-Device-BFF-Key": bff}).json()
    browser = headers(web["access_token"])
    assert client.post("/api/v1/attendance/sessions", headers=browser, json={}).status_code == 403
    assert client.post(f"/api/v1/admin/users/{user.id}/device/reset", headers=browser,
                       json={"reason": "test reset denied"}).status_code == 403

    async def suspend():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            await restrict_binding(db, user=user, actor_id=user.id, binding_id=binding_id,
                                   state="suspended", reason="test loss")
            await db.commit()
            with pytest.raises(ConflictError):
                await activate(db, user, other)

    asyncio.run(suspend())
    assert client.get(auth + "me", headers=mobile).status_code == 401
    assert client.post(auth + "refresh", json={"refresh_token": raw}).status_code == 401
    assert client.get(auth + "me", headers=browser).status_code == 200
    device = client.get(f"/api/v1/admin/users/{user.id}/device", headers=browser).json()
    assert device["status"] == "suspended" and device["id"] == str(binding_id)
    renewed = client.post(auth + "refresh", json={"refresh_token": web["refresh_token"]})
    assert renewed.status_code == 200
    assert client.post(auth + "logout", json={"refresh_token": renewed.json()["refresh_token"]}).status_code == 204
    assert client.get(auth + "me", headers=browser).status_code == 401


def test_competing_registration_and_atomic_replacement(seed):
    user = seed["admin"]

    async def run():
        a, b, foreign = await prepare(seed)

        async def compete(candidate):
            async with AsyncSession(engine, expire_on_commit=False) as db:
                try:
                    binding = await activate(db, user, candidate)
                    await db.commit()
                    return binding
                except ConflictError:
                    return None

        results = await asyncio.gather(compete(a), compete(b))
        winner, = [item for item in results if item]
        next_key = b if winner.key_id == a.id else a
        async with AsyncSession(engine, expire_on_commit=False) as db:
            with pytest.raises(ForbiddenError):
                await activate(db, user, foreign, winner.id)
            with pytest.raises(IntegrityError):
                async with db.begin_nested():
                    db.add(PersonalBinding(user_id=user.id, organization_id=user.organization_id,
                                           employee_id=winner.employee_id, key_id=next_key.id,
                                           state="active", actor_id=user.id, reason="duplicate"))
                    await db.flush()
            await activate(db, user, next_key, winner.id)
            await db.rollback()
            assert (await db.get(PersonalBinding, winner.id)).state == "active"
            replacement = await activate(db, user, next_key, winner.id)
            await restrict_binding(db, user=user, binding_id=replacement.id, actor_id=user.id,
                                   reason="test revocation", state="revoked")
            await db.commit()
            assert sorted(await db.scalars(select(PersonalBinding.state))) == ["replaced", "revoked"]

    asyncio.run(run())


def test_same_key_cannot_replace_another_employees_binding(seed):
    async def run():
        first, second, _ = await prepare(seed)
        admin = seed["admin"]
        async with AsyncSession(engine, expire_on_commit=False) as db:
            coworker = User(organization_id=admin.organization_id, email="worker@example.com",
                            full_name="Worker", password_hash=admin.password_hash)
            db.add(coworker)
            await db.flush()
            db.add(Employee(organization_id=admin.organization_id, user_id=coworker.id,
                            employee_number="TEST2", full_name="Worker"))
            await activate(db, admin, first)
            prior = await activate(db, coworker, second)
            await db.commit()
            prior_id = prior.id
            with pytest.raises(ConflictError):
                await activate(db, coworker, first, prior_id)
            await db.commit()
            assert (await db.get(PersonalBinding, prior_id)).state == "active"

    asyncio.run(run())


@pytest.mark.parametrize("role", ["hr_admin", "super_admin", "office_admin", "bujp_admin", "squad_leader", "employee"])
def test_dashboard_multi_browser_scope(client, seed, monkeypatch, role):
    from sqlalchemy import update
    from app.models.entities import UserRole

    user = seed["admin"]
    settings = get_settings()
    key = secrets.token_hex(32)
    monkeypatch.setattr(settings, "device_web_bff_key", key)
    monkeypatch.setattr(settings, "device_binding_required", True)
    monkeypatch.setattr(settings, "device_binding_enforce_on_refresh", True)

    async def set_role(name):
        async with AsyncSession(engine) as db:
            await db.execute(update(UserRole).where(UserRole.user_id == user.id).values(
                role_id=seed["roles"][name].id, organization_id=user.organization_id))
            await db.commit()

    asyncio.run(set_role(role))
    auth = "/api/v1/auth/"

    def login(device, platform, headers=None):
        return client.post(auth + "login", headers=headers, json={
            "email": user.email, "password": seed["admin_password"],
            "device_id": device, "device_platform": platform,
        })

    assert login("original-phone", "android").status_code == 200
    dashboard = {"X-Device-BFF-Key": key}
    first = login("localhost-browser", "web", dashboard)
    if role == "employee":
        assert first.status_code == 403
        return
    assert first.status_code == 200
    second = login("public-browser", "web", dashboard)
    assert second.status_code == 200
    for session in (first, second):
        headers = {"Authorization": "Bearer " + session.json()["access_token"]}
        assert client.get(auth + "me", headers=headers).status_code == 200
        assert client.post("/api/v1/attendance/sessions", headers=headers, json={}).status_code == 403
    assert login("second-phone", "android").status_code == 403
    assert login("untrusted-browser", "web").status_code == 403
    assert login("original-phone", "android").status_code == 200
    assert client.post(auth + "refresh", json={
        "refresh_token": first.json()["refresh_token"], "device_id": "localhost-browser",
    }).status_code == 200
    asyncio.run(set_role("employee"))
    assert client.get(auth + "me", headers=headers).status_code == 401
    assert client.post(auth + "refresh", json={"refresh_token": second.json()["refresh_token"]}).status_code == 401


def test_mobile_sync_uses_one_access_read_and_rechecks_revocation_after_lock(seed):
    from types import SimpleNamespace

    from fastapi import HTTPException, Request
    from sqlalchemy import event, update

    from app.core.dependencies import get_current_user, require_attendance_session
    from app.core.device_sessions import mobile_access_user
    from app.models.entities import RefreshToken

    async def scenario():
        user = seed["admin"]
        candidate, *_ = await prepare(seed)
        async with AsyncSession(engine, expire_on_commit=False) as db:
            binding = await activate(db, user, candidate)
            tokens = await start_session(
                db, await db.get(User, user.id), audience="mobile", binding_id=binding.id
            )
            await db.commit()

        path = get_settings().api_v1_prefix + "/attendance/sync/batches"
        request = Request({"type": "http", "method": "POST", "route": SimpleNamespace(path=path)})
        async with AsyncSession(engine) as db:
            connection = await db.connection()
            statements = []

            @event.listens_for(connection.sync_connection, "before_cursor_execute")
            def record(_conn, _cursor, statement, *_args):
                statements.append(statement)

            owner = await get_current_user(request, tokens.access_token, db)
            assert owner.id == user.id
            assert len(statements) == 1 and "refresh_tokens" in statements[0]
            _, family, device = request.state.session_scope
            assert await mobile_access_user(db, user.id, uuid4(), device) is None
            assert await mobile_access_user(db, user.id, family, uuid4()) is None
            assert await mobile_access_user(db, uuid4(), family, device) is None

            # Another transaction revokes the family after authentication but
            # before the sensitive write takes its user lock.
            async with AsyncSession(engine) as revoker:
                await revoker.execute(
                    update(RefreshToken)
                    .where(RefreshToken.user_id == user.id, RefreshToken.family_id == family)
                    .values(revoked_at=RefreshToken.created_at)
                )
                await revoker.commit()
            statements.clear()
            with pytest.raises(HTTPException) as denied:
                await require_attendance_session(request, owner, db)
            assert denied.value.status_code == 401
            assert len(statements) == 2
            assert "FOR SHARE" in statements[0] and "refresh_tokens" in statements[1]
            assert await mobile_access_user(db, user.id, family, device) is None

    asyncio.run(scenario())
