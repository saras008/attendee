import asyncio
from datetime import UTC, datetime, timedelta

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.core.config import get_settings
from app.models.entities import MobilePush, PersonalBinding, PolicyNotice
from app.services import mobile_push
from tests.conftest import auth_headers, engine
from tests.test_device_replacements import old  # noqa: F401

URL = "/api/v1/devices/push"


def test_push_delivery(client, seed, old, monkeypatch, tmp_path):  # noqa: F811
    session = old.login().json()
    headers = {"Authorization": "Bearer " + session["access_token"]}
    root = auth_headers(client)
    settings = get_settings()
    key = Fernet.generate_key()
    bearer = tmp_path / "access"
    bearer.write_text("synthetic")
    monkeypatch.setattr(settings, "fcm_project", "staging-trial")
    monkeypatch.setattr(settings, "fcm_token_key", key.decode())
    monkeypatch.setattr(settings, "fcm_access_token_file", str(bearer))
    sessions = async_sessionmaker(engine)
    monkeypatch.setattr(mobile_push, "AsyncSessionLocal", sessions)

    def register(token):
        return client.post(URL, headers=headers, json={"token": token}).status_code

    a, b = "a" * 100, "b" * 100
    assert client.post(URL, headers=root, json={"token": a}).status_code == 403
    assert register("bad") == 422
    assert register(a) == register(b) == 204

    async def seed_notices():
        async with sessions.begin() as db:
            entry = (await db.scalars(select(MobilePush))).one()
            assert b.encode() not in entry.ciphertext
            assert Fernet(key).decrypt(entry.ciphertext) == b.encode()
            binding = await db.get(PersonalBinding, entry.binding_id)
            for user in [binding.user_id, seed["admin"].id]:
                db.add(
                    PolicyNotice(
                        user_id=user,
                        organization_id=binding.organization_id,
                        event="trial",
                        message="Private details",
                        email_pending=False,
                    )
                )

    asyncio.run(seed_notices())
    sent = []

    async def fake(self, url, **kwargs):
        assert url == "https://fcm.googleapis.com/v1/projects/staging-trial/messages:send"
        msg = kwargs["json"]["message"]
        assert msg["token"] == b
        assert set(msg["data"]) == {"event_id"}
        assert "Private details" not in str(msg)
        sent.append(msg)
        return (
            httpx.Response(503, json={})
            if len(sent) == 1
            else httpx.Response(200, json={"name": "ok"})
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake)

    async def exercise():
        await mobile_push.dispatch(settings)
        await mobile_push.dispatch(settings)
        assert len(sent) == 1
        async with sessions.begin() as db:
            items = (
                await db.scalars(select(PolicyNotice).where(PolicyNotice.event == "trial"))
            ).all()
            assert len(items) == 2 and all(x.push_pending for x in items)
            for item in items:
                item.push_after = datetime.now(UTC) - timedelta(seconds=1)
        await mobile_push.dispatch(settings)
        await mobile_push.dispatch(settings)
        assert len(sent) == 2 and sent[0] == sent[1]

    asyncio.run(exercise())
    inbox = "/api/v1/admin/attendance-policies/notices"
    event = sent[0]["data"]["event_id"]
    personal = client.get(inbox, headers=headers)
    assert event in personal.text
    notice = next(row for row in personal.json() if row["id"] == event)
    assert notice["category"] == "system"
    assert "event" not in notice
    assert event not in client.get(inbox, headers=root).text
    assert client.delete(URL, headers=headers).status_code == 204
    assert register(b) == 204
    assert (
        client.post(
            "/api/v1/auth/logout", json={"refresh_token": session["refresh_token"]}
        ).status_code
        == 204
    )

    async def check():
        async with sessions.begin() as db:
            assert not await db.scalar(select(MobilePush))

    asyncio.run(check())
    assert register(b) == 401
