"""Local failure drills. No external provider or non-disposable database is contacted."""

import asyncio
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import httpx
import pytest
from redis.asyncio.connection import ConnectionPool
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app import main
from app.attendance.services import policy_notices
from app.core import database, rate_limit, service_history
from app.jobs import priority_worker
from app.models.entities import CommandNotification, PolicyNotice, ReportFile, SosEvent
from app.phase6 import report_files
from tests.conftest import auth_headers, engine

factory = async_sessionmaker(engine, expire_on_commit=False)
SOS = "/api/v1/guard/sos"


def panic(employee):
    return {
        "office_id": employee["office_id"],
        "latitude": -6.2,
        "longitude": 106.8,
        "gps_accuracy_meters": 12,
        "triggered_at": datetime.now(UTC).isoformat(),
        "idempotency_key": str(uuid4()),
    }


def test_sos_while_export_is_blocked_then_lease_recovery(client, seed, employee, monkeypatch):
    admin = auth_headers(client)
    job = client.post(
        "/api/v1/reports/files",
        headers=admin,
        json={
            "office_id": employee["office_id"],
            "kind": "xlsx",
            "date_from": "2024-01-01",
            "date_to": "2024-12-31",
        },
    )
    assert job.status_code == 202, job.text
    key = UUID(job.json()["id"])
    payload = panic(employee)

    async def run():
        blocked = asyncio.Event()
        release = asyncio.Event()

        render = report_files.build

        async def build(db, row):
            assert row.id == key
            # Hold the first renderer after it has acquired the actual database lease.
            if not blocked.is_set():
                blocked.set()
                await release.wait()
                return b"late", []
            return await render(db, row)

        monkeypatch.setattr(report_files, "build", build)
        first = asyncio.create_task(report_files.run_once(factory))
        await asyncio.wait_for(blocked.wait(), timeout=30)
        try:
            assert not await report_files.run_once(factory)
            for duplicate in (False, True):
                result = await asyncio.wait_for(
                    asyncio.to_thread(client.post, SOS, headers=employee["headers"], json=payload),
                    timeout=30,
                )
                assert result.status_code == 201, result.text
                assert result.json()["duplicate"] is duplicate
                assert not first.done()
            async with factory.begin() as db:
                assert await db.scalar(select(func.count()).select_from(SosEvent)) == 1
                assert (
                    await db.scalar(
                        select(func.count())
                        .select_from(CommandNotification)
                        .where(CommandNotification.notification_type == "sos")
                    )
                    == 1
                )
                row = await db.get(ReportFile, key)
                row.started -= timedelta(minutes=31)
            assert await report_files.run_once(factory)
        finally:
            release.set()
            await first
        async with factory() as db:
            content = await db.scalar(select(ReportFile.content).where(ReportFile.id == key))
            assert content and content.startswith(b"PK")
        assert not await report_files.run_once(factory)

    asyncio.run(run())


def test_notice_priority_retry_and_recovery(seed, monkeypatch, tmp_path):
    config = main.settings
    monkeypatch.setattr(config, "cleanup_state_path", str(tmp_path / "cleanup.json"))
    monkeypatch.setattr(config, "fcm_project", "")
    monkeypatch.setattr(config, "policy_push_url", "https://push.invalid")
    monkeypatch.setattr(config, "policy_push_token", "synthetic")
    monkeypatch.setattr(config, "device_notifications_enabled", False)
    monkeypatch.setattr(policy_notices, "AsyncSessionLocal", factory)
    attempts = []

    async def fake(self, url, *, headers, json):
        assert url == "https://push.invalid" and "latitude" not in json
        attempts.append(headers["Idempotency-Key"])
        return httpx.Response(
            503 if len(attempts) == 1 else 200, request=httpx.Request("POST", url)
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake)

    async def exercise():
        async with factory.begin() as db:
            for event in ["ordinary", "driver-sos:synthetic"]:
                row = PolicyNotice(
                    user_id=seed["admin"].id,
                    organization_id=seed["org"].id,
                    event=event,
                    message="Synthetic",
                    email_pending=False,
                )
                db.add(row)
                await db.flush()
            key = row.id
        ok = await policy_notices.run(check_expiry=False, urgent=True)
        priority_worker.heartbeat("sos", ok)
        assert attempts == [str(key)] and not priority_worker.healthy("sos")
        assert await policy_notices.run(check_expiry=False, urgent=False)
        assert len(attempts) == 2 and attempts[-1] != str(key)
        async with factory.begin() as db:
            row = await db.get(PolicyNotice, key)
            assert row.push_pending and row.push_after
            row.push_after = datetime.now(UTC) - timedelta(seconds=1)
        ok = await policy_notices.run(check_expiry=False, urgent=True)
        priority_worker.heartbeat("sos", ok)
        assert priority_worker.healthy("sos")
        assert await policy_notices.run(check_expiry=False, urgent=True)
        assert attempts[-1] == attempts[0] and len(attempts) == 3
        async with factory() as db:
            assert not (await db.get(PolicyNotice, key)).push_pending

    asyncio.run(exercise())


def test_scheduled_read_only_and_emergency_fallback(client, employee, monkeypatch, tmp_path):
    monkeypatch.setattr(main.settings, "cleanup_state_path", str(tmp_path / "cleanup.json"))
    monkeypatch.setattr(main.vault, "ROOT", tmp_path)
    path = tmp_path / "maintenance-window.json"

    def window(mode, delay=-1, modules=()):
        now = datetime.now(UTC)
        path.write_text(
            json.dumps(
                {
                    "mode": mode,
                    "modules": modules,
                    "starts_at": (now + timedelta(minutes=delay)).isoformat(),
                    "ends_at": (now + timedelta(minutes=30)).isoformat(),
                }
            )
        )
        return client.get("/health/maintenance").json()

    payload = panic(employee)

    def send():
        return client.post(SOS, headers=employee["headers"], json=payload)

    assert window("read_only", delay=5)["state"] == "scheduled"
    assert window("read_only")["state"] == "active"
    assert client.get(SOS, headers=employee["headers"]).status_code == 200
    blocked = send()
    assert blocked.status_code == 503 and "radio" in blocked.json()["detail"]
    assert blocked.headers["retry-after"]
    window("essential")
    assert client.post("/api/v1/reports/files", json={}).status_code == 503
    response = send()
    assert response.status_code == 201 and not response.json()["duplicate"]
    window("read_only", modules=["reports"])
    assert send().json()["duplicate"]
    path.unlink()
    assert client.get("/health/maintenance").json()["state"] == "normal"
    assert send().json()["id"] == response.json()["id"]


@pytest.mark.skipif(
    os.getenv("OUTAGE_DRILL") != "1", reason="Requires disposable Redis and PostGIS"
)
def test_live_dependencies_and_connection_loss(monkeypatch, caplog, tmp_path):
    # Route the application probes to a closing local socket, never stop a service.
    caplog.set_level(logging.INFO, logger="smart_attendance")
    monkeypatch.setattr(main.app.state, "unavailable_dependencies", (), raising=False)

    async def reject(reader, writer):
        writer.close()
        await writer.wait_closed()

    async def exercise():
        async with await asyncio.start_server(reject, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            down = create_async_engine(engine.url.set(port=port), poolclass=NullPool)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=main.app), base_url="http://fixture"
            ) as probe:
                # Fail both dependencies, repeat the same failure, then restore
                # them independently. Readiness must not reopen on partial recovery.
                phases = (
                    (), ("database",), ("database", "redis"), ("database", "redis"),
                    ("redis",), (),
                )
                for minute, offline in enumerate(phases):
                    monkeypatch.setattr(
                        database, "engine", down if "database" in offline else engine
                    )
                    pool = ConnectionPool.from_url(
                        f"redis://127.0.0.1:{port}/0"
                        if "redis" in offline
                        else main.settings.redis_url
                    )
                    monkeypatch.setattr(rate_limit, "_POOL", pool)
                    try:
                        ready = await probe.get("/health/ready")
                        assert ready.status_code == (503 if offline else 200), ready.text
                        assert ready.headers["cache-control"] == "no-store"
                        assert ready.json() == {"status": "unavailable" if offline else "ready"}
                        assert main.app.state.unavailable_dependencies == offline
                        assert (await probe.get("/health/live")).status_code == 200
                        # Record observed probe failures through the monitor's independent sink.
                        values = dict.fromkeys(
                            (*service_history.CORE, *service_history.PARTIAL, "backup"), True
                        )
                        for dependency in main.app.state.unavailable_dependencies:
                            values[dependency] = False
                        service_history.record(
                            tmp_path, tmp_path / "alerts", minute, "pilot", values
                        )
                    finally:
                        await pool.disconnect()
            await down.dispose()

    asyncio.run(exercise())
    notices = [
        json.loads(path.read_text()) for path in sorted((tmp_path / "alerts").glob("*.json"))
    ]
    assert [(n["signal"], n["level"]) for n in notices] == [
        ("database", "critical"),
        ("redis", "critical"),
        ("database", "recovered"),
        ("redis", "recovered"),
    ]
    assert caplog.messages.count("readiness degraded") == 3
    assert caplog.messages.count("readiness recovered") == 1
