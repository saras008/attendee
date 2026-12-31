import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import SecurityProfile, User, UserRole
from app.services.mobile_config import route_feature
from tests.conftest import auth_headers, engine, secondary_headers
from tests.test_web_security import AUTH, Authenticator, account, web_account  # noqa: F401

URL = "/api/v1/admin/mobile-config"


def test_config(client, seed, monkeypatch):
    root = auth_headers(client)
    hr = secondary_headers(client, seed, email="config@example.com", roles=["hr_admin"])
    other = secondary_headers(
        client,
        seed,
        email="outside@example.com",
        roles=["hr_admin"],
        organization_id=seed["other"].id,
    )
    scope = f"organization:{seed['org'].id}"
    assert scope not in client.get(URL + "/scopes", headers=other).json()
    assert client.get(URL, params={"scope": scope}, headers=other).status_code == 404
    p = {
        "scope": scope,
        "base": 0,
        "values": {"leave": True, "branding": "Unit", "brand_color": "#113366", "hr_phone": "+62000"},
        "reason": "Uji batas",
    }

    def post(data, headers=hr, path="/preview"):
        return client.post(URL + path, headers=headers, json=data)

    assert post(dict(p, scope="platform")).status_code == 404
    for key in ("minimum_version", "emergency", "geofence_radius", "biometric_enabled"):
        assert post(dict(p, values={key: True})).status_code == 422
    for key, value in (("brand_color", "#EEEEEE"), ("hr_phone", "abc"), ("brand_logo", "broken"), ("operations_phone", "112")):
        assert post(dict(p, values={key: value})).status_code == 422
    preview = post(p)
    assert preview.status_code == 200, preview.text
    assert preview.json()["impact"]["employees"] >= 1
    stale = dict(p, fingerprint=preview.json()["fingerprint"])
    assert post(stale, hr, "/apply").status_code == 403

    async def verified(*args):
        pass

    monkeypatch.setattr("app.api.v1.endpoints.mobile_config.require_step_up", verified)

    def apply(data, headers=hr):
        preview = post(data, headers)
        assert preview.status_code == 200, preview.text
        response = post(dict(data, fingerprint=preview.json()["fingerprint"]), headers, "/apply")
        assert response.status_code == 200, response.text
        return response.json()["version"]

    platform = apply(
        dict(p, scope="platform", values={"leave": False, "minimum_version": "1.2.3"}), root
    )
    assert post(stale, hr, "/apply").status_code == 409
    first = apply(p)
    assert post(p).status_code == 409
    current = client.get(URL, headers=hr, params={"scope": scope}).json()
    assert current["history"][0]["version"] == first
    assert current["effective"]["leave"]["version"] == platform
    mine = "/api/v1/config/mobile"
    assert client.get(mine, headers=hr).json()["leave"]["value"] is False
    assert client.get(mine, headers=hr).json()["hr_phone"]["value"] == "+62000"
    assert "hr_phone" not in client.get(mine, headers=other).json()
    assert "branding" not in client.get(mine, headers=other).json()
    second = apply(dict(p, base=first, values={"branding": "Updated"}))
    assert client.get(mine, headers=hr).json()["branding"]["value"] == "Updated"
    restore = {"scope": scope, "base": second, "restore": first, "reason": "Pulihkan"}
    assert post(restore, other).status_code == 404
    assert post(dict(restore, restore=platform)).status_code == 404
    assert apply(restore) > second
    assert client.get(mine, headers=hr).json()["branding"]["value"] == "Unit"


def test_routes():
    assert route_feature("/attendance/check-out") is None
    assert route_feature("/attendance/check-in") == "attendance"
    assert route_feature("/driver/sos") == "sos"
    assert route_feature("/guard/visitors") == "visitors"


def test_active_mobile_session(client, seed, enrolled_employee, monkeypatch):
    from app.core.config import get_settings
    from tests.test_device_replacements import Phone

    root = auth_headers(client)
    for key in (
        "device_proofs_enabled",
        "device_registration_enabled",
        "device_replacement_enabled",
    ):
        monkeypatch.setattr(get_settings(), key, True)
    phone = Phone(client).headers()
    assert client.get(URL + "/scopes", headers=phone).status_code == 403
    path = "/api/v1/leave/types"
    assert client.get(path, headers=phone).status_code == 200
    org = seed["org"].id
    site = enrolled_employee["office_id"]

    async def verified(*args):
        pass

    monkeypatch.setattr("app.api.v1.endpoints.mobile_config.require_step_up", verified)
    for scope, values in [
        (f"service:{org}:security", {"patrol": False}),
        (f"office:{org}:{site}", {"emergency": "112", "operations_phone": "555", "leave": False, "patrol": True}),
    ]:
        p = {"scope": scope, "base": 0, "reason": "Uji sesi", "values": values}
        preview = client.post(URL + "/preview", headers=root, json=p)
        assert preview.status_code == 200, preview.text
        p["fingerprint"] = preview.json()["fingerprint"]
        assert client.post(URL + "/apply", headers=root, json=p).status_code == 200
    mine = client.get("/api/v1/config/mobile", headers=phone)
    assert mine.json()["operations_phone"]["value"] == "555"
    assert mine.json()["emergency"]["value"] == "112"
    assert mine.json()["patrol"]["value"] is False
    assert client.get(path, headers=phone).status_code == 403


def test_web_approval(client, account, seed, monkeypatch):  # noqa: F811
    login, _, _ = account
    org = seed["org"].id
    reviewer, outsider = uuid4(), uuid4()
    code = uuid4().hex

    async def setup():
        async with AsyncSession(engine) as db:
            for uid, tenant, role in [
                (reviewer, org, "hr_admin"),
                (outsider, seed["other"].id, "hr_admin"),
            ]:
                db.add(
                    User(
                        id=uid,
                        organization_id=tenant,
                        email=f"{uid}@example.com",
                        full_name="Reviewer",
                        password_hash=seed["admin"].password_hash,
                    )
                )
                await db.flush()
                db.add(
                    UserRole(user_id=uid, role_id=seed["roles"][role].id, organization_id=tenant)
                )
                db.add(
                    SecurityProfile(
                        user_id=uid,
                        organization_id=tenant,
                        verified_email="test@example.com",
                        enrollment_hash=hash_token(code),
                        enrollment_until=datetime.now(UTC) + timedelta(minutes=10),
                    )
                )

            await db.commit()

    asyncio.run(setup())
    _, browser, issue = web_account(account)
    maker = {"Authorization": "Bearer " + issue(browser)["access_token"]}

    def authenticate(uid):
        key = Authenticator()
        args = {"email": f"{uid}@example.com", "device_id": str(uuid4())}
        challenge = login(**args, onboarding_code=code).json()
        login(**args, onboarding_code=code, proof=key.respond(challenge))
        return {
            "Authorization": "Bearer "
            + login(**args, proof=key.respond(login(**args).json())).json()["access_token"]
        }

    checker, foreign = authenticate(reviewer), authenticate(outsider)
    monkeypatch.setattr(get_settings(), "app_env", "staging")
    queue = AUTH + "web/reviews"
    data = {
        "scope": f"organization:{org}",
        "base": 0,
        "values": {"leave": False},
        "reason": "Uji persetujuan",
    }
    preview = client.post(URL + "/preview", headers=maker, json=data)
    data["fingerprint"] = preview.json()["fingerprint"]

    def submit():
        return client.post(URL + "/apply", headers=maker, json=data)

    assert submit().status_code == 409
    key = client.get(queue, headers=maker).json()[0]["id"]
    for actor, status in [(maker, 403), (foreign, 404), (checker, 204)]:
        assert (
            client.post(queue + "/" + key, headers=actor, json={"approve": True}).status_code
            == status
        )
    result = submit()
    assert result.status_code == 200, result.text
    assert submit().status_code == 409


def test_migration_in_disposable_schema():
    from importlib import import_module

    from alembic.migration import MigrationContext
    from alembic.operations import Operations

    migration = import_module("migrations.versions.0103_mobile_revisions")

    def check(conn):
        conn.exec_driver_sql("CREATE SCHEMA test_mobile_revision")
        conn.exec_driver_sql("SET LOCAL search_path TO test_mobile_revision")
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
            assert conn.exec_driver_sql("SELECT count(*) FROM mobile_revisions").scalar() == 0
            migration.downgrade()
            assert conn.exec_driver_sql("SELECT to_regclass('mobile_revisions')").scalar() is None

    async def run():
        async with engine.connect() as conn:
            await conn.run_sync(check)
            await conn.rollback()

    asyncio.run(run())
