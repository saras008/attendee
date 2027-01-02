"""Synthetic sessions only, including stale browser state after a token rotation."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import hash_token
from app.models.entities import RefreshToken, User
from tests.conftest import engine
from tests.test_web_security import AUTH, account, age_session, set_role, web_account  # noqa: F401


def me(client, tokens):
    return client.get(AUTH + "me", headers={"Authorization": "Bearer " + tokens["access_token"]})


@pytest.mark.parametrize("ending", ["logout", "reused_refresh"])
def test_end_rotated_family_only_for_its_owner(client, account, seed, ending):  # noqa: F811
    _, browser, issue = web_account(account)
    original = issue(browser)
    other_session = issue(str(uuid4()))
    request = {"device_id": browser, "refresh_token": original["refresh_token"]}
    successor = client.post(AUTH + "refresh", json=request).json()
    assert me(client, successor).status_code == 200

    # Family IDs are generated server-side. An independent tenant with a
    # deliberately coincident ID must remain outside the revocation scope.
    async def another_org():
        async with AsyncSession(engine) as db:
            family = await db.scalar(
                select(RefreshToken.family_id).where(
                    RefreshToken.token_hash == hash_token(successor["refresh_token"])
                )
            )
            owner = User(
                organization_id=seed["other"].id,
                email="owner@other.example.org",
                full_name="Other",
                password_hash=seed["admin"].password_hash,
                is_active=True,
            )
            db.add(owner)
            await db.flush()
            session = RefreshToken(
                id=uuid4(),
                user_id=owner.id,
                token_hash=hash_token(str(uuid4())),
                family_id=family,
                expires_at=datetime.now(UTC) + timedelta(hours=1),
                audience="web",
            )
            db.add(session)
            session_id = session.id
            await db.commit()
            return session_id

    async def check_unrelated(session_id):
        async with AsyncSession(engine) as db:
            assert (await db.get(RefreshToken, session_id)).revoked_at is None

    session_id = asyncio.run(another_org())
    if ending == "logout":
        for _ in range(2):
            assert client.post(AUTH + "logout", json=request).status_code == 204
    else:
        assert client.post(AUTH + "refresh", json=request).status_code == 401
    assert me(client, successor).status_code == 401
    assert me(client, other_session).status_code == 200
    asyncio.run(check_unrelated(session_id))


def test_web_checks_enrolled_role_and_factor_time_on_every_use(client, account, seed, monkeypatch):  # noqa: F811
    _, browser, issue = web_account(account)
    monkeypatch.setattr(get_settings(), "web_mfa_enabled", False)
    for invalid in (None, datetime.now(UTC) + timedelta(hours=1)):
        tokens = issue(browser)
        assert me(client, tokens).status_code == 200
        age_session(tokens, mfa_at=invalid)
        assert me(client, tokens).status_code == 401
        assert (
            client.post(
                AUTH + "refresh",
                json={
                    "device_id": browser,
                    "refresh_token": tokens["refresh_token"],
                },
            ).status_code
            == 401
        )

    tokens = issue(browser)
    set_role(seed, "employee")
    assert me(client, tokens).status_code == 401
    assert (
        client.post(
            AUTH + "refresh",
            json={
                "device_id": browser,
                "refresh_token": tokens["refresh_token"],
            },
        ).status_code
        == 401
    )
