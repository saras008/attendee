"""Exercise a fresh, explicitly disposable database with the real login schema."""

import asyncio
import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from app import bootstrap
from app.core.config import get_settings
from app.core.security import verify_password
from app.models.entities import User
from tests.conftest import _reset_database, engine


def test_first_admin_requires_login_compatible_credentials(monkeypatch):
    factory = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(bootstrap, "AsyncSessionLocal", factory)
    settings = get_settings()
    password = secrets.token_hex(32)
    address = "admin@mobile-staging.example.org"

    async def run():
        await _reset_database()
        for invalid_email, invalid_password in (
            ("admin@staging.example.test", password),
            ("admin@staging.attendance.test", password),
            (address, secrets.token_hex(65)),
        ):
            monkeypatch.setattr(settings, "bootstrap_admin_email", invalid_email)
            monkeypatch.setattr(settings, "bootstrap_admin_password", invalid_password)
            with pytest.raises(RuntimeError, match="login requirements") as error:
                await bootstrap.bootstrap()
            assert invalid_password not in str(error.value)
            assert invalid_email not in str(error.value)
            async with factory() as db:
                assert await db.scalar(select(User.id)) is None

        monkeypatch.setattr(settings, "bootstrap_admin_email", address)
        monkeypatch.setattr(settings, "bootstrap_admin_password", password)
        await bootstrap.bootstrap()
        # Restarting a populated installation must never rewrite a login.
        monkeypatch.setattr(settings, "bootstrap_admin_email", "retired@staging.example.test")
        await bootstrap.bootstrap()
        async with factory() as db:
            admin = (await db.scalars(select(User))).one()
            assert admin.email == address
            assert verify_password(password, admin.password_hash)

    asyncio.run(run())
