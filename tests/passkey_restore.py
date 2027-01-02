"""Fresh, separately attested PostGIS instances only. Do not accept arbitrary DB endpoints."""

import asyncio
import base64
import io
import os
import re
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path
from time import monotonic, time

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import bootstrap
from app.backups import vault
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import RefreshToken, User
from app.security import database_roles as roles
from tests.conftest import app, engine
from tests.disposable import attest, check_target


async def ensure_empty(target, marker):
    check_target(get_settings().app_env, target.url, marker)
    async with target.begin() as connection:
        await attest(connection, marker)
        if await connection.scalar(
            text(
                "SELECT to_regclass('public.alembic_version') IS NOT NULL OR to_regclass('public.users') IS NOT NULL"
            )
        ):
            raise RuntimeError("Fresh database required")


async def provision(target, marker, action):
    check_target(get_settings().app_env, target.url, marker)
    async with target.begin() as connection:
        await attest(connection, marker)
        raw = await connection.get_raw_connection()
        await action(raw.driver_connection)


def role_engine(target, role):
    url = target.url.set(username=role, password=os.environ[f"{role.upper()}_PASSWORD"])
    return create_async_engine(url, poolclass=NullPool)


def use_api(target, monkeypatch):
    factory = async_sessionmaker(role_engine(target, roles.API), expire_on_commit=False)

    async def api_session():
        async with factory() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, api_session)


def migrate(monkeypatch):
    marker = os.environ["FIXTURE_DB_MARKER"]
    asyncio.run(ensure_empty(engine, marker))
    for role in roles.LOGINS:
        monkeypatch.setenv(f"{role.upper()}_PASSWORD", secrets.token_urlsafe(36))
    asyncio.run(provision(engine, marker, roles.prepare))
    migration = role_engine(engine, roles.MIGRATION)
    env = {**os.environ, "DATABASE_URL": migration.url.render_as_string(hide_password=False)}
    for args in (("upgrade", "head"), ("current", "--check-heads")):
        subprocess.run([sys.executable, "-m", "alembic", *args], check=True, env=env)
    return async_sessionmaker(migration, expire_on_commit=False)


def grant_api(monkeypatch):
    asyncio.run(provision(engine, os.environ["FIXTURE_DB_MARKER"], roles.grant))
    use_api(engine, monkeypatch)


def postgres(cid, marker, *args, data=None):
    if not re.fullmatch("[0-9a-f]{64}", cid):
        raise RuntimeError("Expected fixture container")
    # Recheck the local socket within each container before running the DB utility.
    guard = """
    set -eu
    actual=$(psql -XAtw -d attendance_test -c "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname=current_database()")
    test "$actual" = "disposable:$1"
    shift
    exec "$@"
    """
    env = {"HOME": os.environ["DOCKER_HOME"], "PATH": os.environ["PATH"]}
    if "DOCKER_HOST" in os.environ:
        env["DOCKER_HOST"] = os.environ["DOCKER_HOST"]
    return subprocess.run(
        [
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            cid,
            "sh",
            "-ec",
            guard,
            "fixture",
            marker,
            *args,
        ],
        check=True,
        env=env,
        input=data,
        stdout=subprocess.PIPE,
        timeout=180,
    ).stdout


def restore_and_verify(client, login, respond, user_id, monkeypatch):
    source = os.environ["PASSKEY_SOURCE_CID"]
    destination = os.environ["PASSKEY_RESTORE_CID"]
    original = os.environ["FIXTURE_DB_MARKER"]
    marker = os.environ["PASSKEY_RESTORE_MARKER"]
    port = int(os.environ["PASSKEY_RESTORE_PORT"])
    if source == destination or original == marker or port == engine.url.port:
        raise RuntimeError("Independent restore target required")
    target = create_async_engine(engine.url.set(port=port), poolclass=NullPool)
    factory = async_sessionmaker(role_engine(target, roles.MIGRATION), expire_on_commit=False)
    asyncio.run(ensure_empty(target, marker))

    async def snapshot(database, expected_marker):
        check_target(get_settings().app_env, database.url, expected_marker)
        async with database.begin() as connection:
            await attest(connection, expected_marker)
            identity = (await connection.execute(select(User.id))).scalar_one()
            revision = (
                await connection.execute(text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
            count = await connection.scalar(select(func.count()).select_from(RefreshToken))
            return identity, revision, count

    before = asyncio.run(snapshot(engine, original))
    assert before[0] == user_id and before[2] == 1
    stamp = int(time())
    size = int(
        postgres(
            source,
            original,
            "psql",
            "-XAtw",
            "-d",
            "attendance_test",
            "-c",
            "SELECT pg_database_size(current_database())",
        )
    )
    flags = ("--no-owner", "--no-acl", "-d", "attendance_test")
    dump = postgres(source, original, "pg_dump", "-Fc", *flags)
    with tempfile.TemporaryDirectory() as folder, monkeypatch.context() as patch:
        patch.setattr(vault, "ROOT", Path(folder))
        patch.setenv("DATABASE_BACKUP_KEY", base64.b64encode(secrets.token_bytes(32)).decode())
        with (
            tempfile.TemporaryFile(dir=folder) as archive,
            tempfile.TemporaryFile(dir=folder) as plain,
        ):
            vault.encrypt(io.BytesIO(dump), archive, stamp, size)
            del dump
            started = monotonic()
            asyncio.run(provision(target, marker, roles.prepare))
            if vault.decrypt(archive, plain) != (stamp, size):
                raise RuntimeError("Archive mismatch")
            plain.seek(0)
            postgres(destination, marker, "pg_restore", "-e", "-1", *flags, data=plain.read())
    asyncio.run(provision(target, marker, roles.grant))
    assert asyncio.run(snapshot(target, marker)) == before

    with monkeypatch.context() as patch:
        patch.setattr(bootstrap, "AsyncSessionLocal", factory)
        use_api(target, patch)
        asyncio.run(bootstrap.bootstrap())
        challenge = login().json()
        assert "access_token" not in challenge
        proof = respond(challenge)
        result = login(proof=proof)
        assert result.status_code == 200
        token = result.json()["access_token"]
        assert login(proof=proof).status_code == 409
        profile = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer " + token})
        assert profile.status_code == 200
        assert profile.json()["id"] == str(user_id)
        elapsed = monotonic() - started

    after = asyncio.run(snapshot(target, marker))
    assert after == (*before[:2], before[2] + 1)
    assert asyncio.run(snapshot(engine, original)) == before
    print(f"Verified independent restore, revision={before[1]}, restore_to_profile_s={elapsed:.3f}")
