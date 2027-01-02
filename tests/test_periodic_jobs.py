"""Offline checks. No API socket or database is used."""

import asyncio
import os
import sys
from collections import Counter
from contextlib import AsyncExitStack
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from app import main
from app.attendance.services import policy_notices
from app.core import database
from app.core.periodic_jobs import periodic_jobs
from app.services import employment_review, placement_service


async def test_primary_only_one_publisher_and_job_set(monkeypatch, tmp_path):
    starts = Counter()
    running = Counter()
    closed = AsyncMock()
    db_closed = AsyncMock()
    monkeypatch.setattr(database, "close_pools", db_closed)
    monkeypatch.setattr(main, "close_rate_limit_pool", closed)
    monkeypatch.setattr(main.settings, "cluster_node", "primary")
    monkeypatch.setattr(main.settings, "cleanup_state_path", str(tmp_path / "cleanup.json"))
    monkeypatch.setattr(main.settings, "device_notifications_enabled", True)
    monkeypatch.setenv("SEPARATE_QUEUE_WORKERS", "1")

    def job(name):
        async def run(*_):
            starts[name] += 1
            running[name] += 1
            try:
                await asyncio.Event().wait()
            finally:
                running[name] -= 1

        return run

    monkeypatch.setattr(main, "run_periodically", job("cleaning"))
    monkeypatch.setattr(main.cluster_maintenance, "publish", job("publisher"))
    monkeypatch.setattr(main.apk_security, "purge", job("retention"))
    monkeypatch.setattr(main.device_notices, "run", job("devices"))
    monkeypatch.setattr(placement_service, "run_periodically", job("placements"))
    monkeypatch.setattr(employment_review, "run_periodically", job("employment"))
    monkeypatch.setattr(policy_notices, "run_periodically", job("unexpected_queue"))
    monkeypatch.setattr(main.report_files, "run_periodically", job("unexpected_report"))

    expected = Counter(
        ["cleaning", "publisher", "retention", "devices", "placements", "employment"]
    )
    async with AsyncExitStack() as processes:
        for _ in range(4):
            await processes.enter_async_context(main.lifespan(FastAPI()))
        await asyncio.sleep(0.05)
        assert starts == running == expected
    assert running.total() == 0
    assert closed.await_count == db_closed.await_count == 4


async def test_waiter_takes_over_after_leader_crash(tmp_path):
    # Start an independent process with its own event loop, like Uvicorn spawn.
    ready = tmp_path / "ready"
    lock = tmp_path / "api-periodic.lock"
    leader = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        """
import asyncio
import sys
from pathlib import Path
from app.core.periodic_jobs import periodic_jobs

async def job():
    Path(sys.argv[2]).touch()
    await asyncio.Event().wait()

async def main():
    async with periodic_jobs({"publisher": job}, Path(sys.argv[1])):
        await asyncio.sleep(20)

asyncio.run(main())
""",
        str(lock),
        str(ready),
        cwd=Path(__file__).resolve().parents[1],
        env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)},
    )
    published = asyncio.Event()

    async def standby():
        published.set()
        await asyncio.Event().wait()

    try:
        async with asyncio.timeout(5):
            while not ready.exists():
                assert leader.returncode is None
                await asyncio.sleep(0.02)
        async with periodic_jobs({"publisher": standby}, lock):
            await asyncio.sleep(0.1)
            assert not published.is_set()
            leader.kill()
            await asyncio.wait_for(leader.wait(), 5)
            await asyncio.wait_for(published.wait(), timeout=3)
    finally:
        if leader.returncode is None:
            leader.kill()
            await asyncio.wait_for(leader.wait(), 5)


async def test_primary_refuses_missing_state_volume(tmp_path):
    with pytest.raises(FileNotFoundError):
        async with periodic_jobs(
            {"worker": AsyncMock()}, tmp_path / "missing" / "api-periodic.lock"
        ):
            pytest.fail("Admitted traffic without an operational lock")


async def test_shutdown_keeps_lock_until_jobs_finish(tmp_path):
    lock = tmp_path / "api-periodic.lock"
    acquired = asyncio.Event()
    stopping = asyncio.Event()
    drained = asyncio.Event()
    takeover = asyncio.Event()

    async def active():
        acquired.set()
        try:
            await asyncio.Event().wait()
        finally:
            stopping.set()
            await drained.wait()

    async def standby():
        takeover.set()
        await asyncio.Event().wait()

    async def owner():
        async with periodic_jobs({"job": active}, lock):
            await acquired.wait()

    process = asyncio.create_task(owner())
    await asyncio.wait_for(stopping.wait(), 2)
    try:
        async with periodic_jobs({"job": standby}, lock):
            await asyncio.sleep(0.05)
            assert not takeover.is_set()
            drained.set()
            await asyncio.wait_for(takeover.wait(), 3)
    finally:
        drained.set()
        await asyncio.wait_for(process, 2)
