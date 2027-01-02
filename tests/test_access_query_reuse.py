"""Reusing an authentication statement must never reuse the previous decision."""

from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request

from app.core import dependencies, device_sessions
from app.models.entities import User


@pytest.mark.asyncio
async def test_eligibility_and_token_version_are_fresh(monkeypatch):
    first = User(id=uuid4(), organization_id=uuid4(), token_version=1, is_active=True)
    second = User(id=uuid4(), organization_id=uuid4(), token_version=2, is_active=True)
    db = SimpleNamespace(bind=None, scalar=AsyncMock(side_effect=[first, second, None]))
    monkeypatch.setattr(dependencies, "valid_session", AsyncMock(return_value=True))
    monkeypatch.setattr(dependencies, "get_settings", lambda: SimpleNamespace(web_mfa_enabled=False))
    monkeypatch.setattr(dependencies, "decode_access_token", lambda sub: {"sub": sub, "ver": 1})

    async def authenticate(user):
        return await dependencies.get_current_user(Request({"type": "http"}), str(user.id), db)

    assert await authenticate(first) is first
    for user in (second, first):
        with pytest.raises(HTTPException) as exc:
            await authenticate(user)
        assert exc.value.status_code == 401
    calls = db.scalar.await_args_list
    assert all(c.args[0] is device_sessions.access_user_query() for c in calls)
    assert [c.args[1]["auth_user_id"] for c in calls] == [first.id, second.id, first.id]


@pytest.mark.asyncio
async def test_roles_and_registration_reload_with_current_scope(monkeypatch):
    monkeypatch.setattr(device_sessions, "get_settings", lambda: SimpleNamespace(web_mfa_enabled=True))
    users = [User(id=uuid4(), organization_id=uuid4()) for _ in range(2)]
    db = SimpleNamespace(
        scalars=AsyncMock(side_effect=[["super_admin"], [], []]),
        scalar=AsyncMock(side_effect=[None, object()]),
    )
    assert await device_sessions.requires_web_mfa(db, users[0])
    assert not await device_sessions.requires_web_mfa(db, users[1])
    assert await device_sessions.requires_web_mfa(db, users[0])
    expected = [{"auth_user_id": u.id, "auth_org_id": u.organization_id} for u in users]
    assert [c.args[1] for c in db.scalars.await_args_list] == [*expected, expected[0]]
    assert [c.args[1] for c in db.scalar.await_args_list] == expected[::-1]
