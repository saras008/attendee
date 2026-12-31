import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import CriticalApproval, SecurityProfile, User, UserRole
from tests.conftest import engine
from tests.test_web_security import AUTH, Authenticator, account, web_account  # noqa: F401


def test_independent_role_change(client, account, seed, monkeypatch):
    login, _, _ = account
    org = seed["org"].id
    target, reviewer, outsider = uuid4(), uuid4(), uuid4()
    code = uuid4().hex

    async def setup():
        async with AsyncSession(engine) as db:
            for uid, tenant, role in [(target, org, "employee"), (reviewer, org, "hr_admin"),
                                      (outsider, seed["other"].id, "hr_admin")]:
                db.add(User(id=uid, organization_id=tenant, email=f"{uid}@example.com",
                            full_name="Reviewer", password_hash=seed["admin"].password_hash))
                await db.flush()
                db.add(UserRole(user_id=uid, role_id=seed["roles"][role].id, organization_id=tenant))
                db.add(SecurityProfile(user_id=uid, organization_id=tenant, verified_email="test@example.com",
                                       enrollment_hash=hash_token(code),
                                       enrollment_until=datetime.now(timezone.utc)+timedelta(minutes=10)))
            db.add(UserRole(user_id=seed["admin"].id, role_id=seed["roles"]["hr_admin"].id, organization_id=org))
            await db.commit()
    asyncio.run(setup())
    _, browser, issue = web_account(account)
    maker = {"Authorization": "Bearer " + issue(browser)["access_token"]}

    def authenticate(uid):
        key = Authenticator()
        args = dict(email=f"{uid}@example.com", device_id=str(uuid4()))
        challenge = login(**args, onboarding_code=code).json()
        login(**args, onboarding_code=code, proof=key.respond(challenge))
        return {"Authorization": "Bearer " + login(**args, proof=key.respond(login(**args).json())).json()["access_token"]}
    checker, foreign = authenticate(reviewer), authenticate(outsider)
    monkeypatch.setattr(get_settings(), "app_env", "staging")
    url = f"/api/v1/admin/users/{target}/roles"
    queue = AUTH + "web/reviews"
    payload = {"roles": [{"name": "hr_admin", "organization_id": str(org)}], "reason": "Versi pertama"}

    def submit():
        return client.patch(url, headers=maker, json=payload).status_code

    def decide(key, headers):
        return client.post(queue + "/" + key, headers=headers, json={"approve": True}).status_code

    assert submit() == 409
    key = client.get(queue, headers=maker).json()[0]["id"]
    assert decide(key, maker) == 403
    assert not client.get(queue, headers=foreign).json()
    assert decide(key, foreign) == 404
    assert decide(key, checker) == 204
    assert decide(key, checker) == 409
    payload["reason"] = "Versi kedua"
    assert submit() == 409
    changed = client.get(queue, headers=checker).json()[0]["id"]
    assert key != changed and decide(changed, checker) == 204

    async def demote():
        async with AsyncSession(engine) as db:
            await db.execute(update(UserRole).where(UserRole.user_id == reviewer)
                             .values(role_id=seed["roles"]["supervisor"].id))
            await db.commit()
    asyncio.run(demote())
    assert submit() == 409
    new = client.get(queue, headers=maker).json()[0]["id"]
    assert decide(new, checker) == 404

    async def promote():
        async with AsyncSession(engine) as db:
            await db.execute(update(UserRole).where(UserRole.user_id == reviewer)
                             .values(role_id=seed["roles"]["hr_admin"].id))
            await db.commit()
    asyncio.run(promote())
    assert decide(new, checker) == 204
    assert submit() == 200
    assert submit() == 409
    pending = client.get(queue, headers=maker).json()[0]["id"]
    assert client.post(queue + "/" + pending, headers=checker, json={"approve": False}).status_code == 204
    assert decide(pending, checker) == 409
    assert submit() == 409

    async def verify():
        async with AsyncSession(engine) as db:
            assert sorted(await db.scalars(select(CriticalApproval.state))) == [
                "consumed", "invalidated", "invalidated", "pending", "rejected"]
    asyncio.run(verify())


def test_billing_generator_cannot_decide_own_run(seed):
    from datetime import date
    import pytest
    from app.billing.service import decide_run
    from app.core.exceptions import ForbiddenError
    from app.models.entities import BillingRun
    from app.permissions.context import TenantContext

    async def scenario():
        async with AsyncSession(engine, expire_on_commit=False) as db:
            actor = await db.get(User, seed["admin"].id)
            ctx = TenantContext(user=actor, roles={"super_admin", "hr_admin"})
            run = BillingRun(organization_id=actor.organization_id, generated_by=actor.id,
                             period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
                             status="pending_approval", idempotency_key=str(uuid4()))
            db.add(run)
            await db.flush()
            for decision in (True, False):
                with pytest.raises(ForbiddenError):
                    await decide_run(db, ctx, run.id, approve=decision, note=None)
            assert run.status == "pending_approval"
    asyncio.run(scenario())
