"""Signed mobile submissions over TCP with retries routed to the other worker."""

import asyncio
import json
import os
import resource
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import UUID, uuid4

import httpx
import pytest
from redis import Redis
from sqlalchemy import event

from scripts.scale_mobile import p95_seconds, schedule
from tests import conftest as fixtures
from tests import test_pilot_capacity as capacity
from tests.disposable import attest, check_target


def configure(settings, directory):
    settings.device_proofs_enabled = True
    settings.device_registration_enabled = True
    settings.biometric_enabled = True
    settings.attendance_evidence_enabled = True
    settings.attendance_evidence_local_dir = str(directory)
    settings.attendance_evidence_storage_backend = "local"


def serve(fd, root, index):
    import uvicorn

    from app.core.database import engine

    async def verify():
        marker = os.environ["FIXTURE_DB_MARKER"]
        check_target(fixtures.settings.app_env, engine.url, marker)
        async with fixtures.engine.connect() as conn:
            await attest(conn, marker)

    asyncio.run(verify())
    listener = socket.socket(fileno=fd)
    assert listener.getsockname()[0] == "127.0.0.1"
    assert engine.pool.size() == 8
    configure(fixtures.settings, root)
    fixtures.settings.rate_limit_enabled = True
    fixtures.settings.attendance_rate_limit_window_seconds = 900
    pipeline = fixtures._build_pipeline()
    fixtures.app.dependency_overrides[fixtures.get_face_pipeline] = lambda: pipeline
    stats = {"requests": 0, "peak": 0, "sql_calls": 0}

    # Test-only aggregate timings on a single event loop. Do not record SQL
    # text or bind values. Acquisition includes connection setup and pre-ping.
    pool = engine.pool
    connect = pool.connect
    acquire = []
    borrowed = []
    statements = []
    leases = {}
    stats["opened"] = 0
    stats["full_at_acquire"] = 0

    def acquire_connection():
        if pool.checkedout() >= pool.size():
            stats["full_at_acquire"] += 1
        before = time.monotonic()
        connection = connect()
        acquire.append(time.monotonic() - before)
        return connection

    @event.listens_for(pool, "connect")
    def opened(*_):
        stats["opened"] += 1

    @event.listens_for(pool, "checkout")
    def checkout(dbapi, record, proxy):
        stats["peak"] = max(stats["peak"], pool.checkedout())
        leases[record] = time.monotonic()

    @event.listens_for(pool, "checkin")
    def checkin(dbapi, record):
        borrowed.append(time.monotonic() - leases.pop(record))

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def query(conn, cursor, sql, params, context, many):
        stats["sql_calls"] += 1
        context.drill_started = time.monotonic()

    @event.listens_for(engine.sync_engine, "after_cursor_execute")
    def complete(conn, cursor, sql, params, context, many):
        statements.append(time.monotonic() - context.drill_started)

    start = time.process_time()

    async def measured(scope, receive, send):
        await fixtures.app(scope, receive, send)
        stats["requests"] += 1
        if stats["requests"] == capacity.COUNT:
            stats["cpu_seconds"] = round(time.process_time() - start, 3)
            rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            stats["rss_mib"] = round(rss / (1024**2 if sys.platform == "darwin" else 1024), 2)
            stats.update(
                acquisitions=len(acquire),
                returned=len(borrowed),
                completed=len(statements),
                acquire_p95_ms=capacity.p95(acquire),
                held_p95_ms=capacity.p95(borrowed),
                statement_p95_ms=capacity.p95(statements),
                acquire_total_s=round(sum(acquire), 4),
                held_total_s=round(sum(borrowed), 4),
                statement_total_s=round(sum(statements), 4),
            )
            (root / f"{index}.json").write_text(json.dumps(stats))

    server = uvicorn.Server(
        uvicorn.Config(
            measured, lifespan="off", access_log=False, proxy_headers=False, log_level="critical"
        )
    )
    listener.listen()
    (root / f"{index}.ready").touch()
    with patch.object(pool, "connect", acquire_connection):
        server.run(sockets=[listener])


@contextmanager
def node(root, index):
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        fd = listener.fileno()
        proc = subprocess.Popen(
            [sys.executable, "-m", "tests.test_mobile_sync_http", str(fd), str(root), str(index)],
            pass_fds=(fd,),
        )
        try:
            deadline = time.monotonic() + 60
            while not (root / f"{index}.ready").exists():
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Local API worker did not start")
                time.sleep(0.1)
            with httpx.Client(
                base_url=f"http://127.0.0.1:{listener.getsockname()[1]}",
                trust_env=False,
                timeout=60,
            ) as http:
                yield http
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


@pytest.mark.skipif(os.getenv("MOBILE_SYNC_HTTP") != "1", reason="Disposable HTTP drill only")
def test_http_sync(client, seed, enrolled_employee, tmp_path, monkeypatch):
    settings = fixtures.settings
    for key in (
        "device_proofs_enabled",
        "device_registration_enabled",
        "biometric_enabled",
        "attendance_evidence_enabled",
        "attendance_evidence_local_dir",
        "attendance_evidence_storage_backend",
    ):
        monkeypatch.setattr(settings, key, getattr(settings, key))
    configure(settings, tmp_path)
    assert settings.redis_url.startswith("redis://127.0.0.1:")
    preparing = time.monotonic()
    people = asyncio.run(capacity.workers(seed, enrolled_employee))
    with ThreadPoolExecutor(4) as pool:
        backlog = list(pool.map(lambda row: capacity.prepare(client, seed, row), people.items()))
    print(f"Prepared {capacity.REGISTERED} accounts and {len(backlog)} signed captures", flush=True)
    with ExitStack() as stack:
        nodes = [stack.enter_context(node(tmp_path, i)) for i in range(2)]
        retry_times = [None] * capacity.COUNT
        initial_load = os.getloadavg()[0]
        released = time.monotonic()

        def submit(job):
            index, (person, local_id, headers, envelope) = job
            started = time.monotonic()
            if started - released >= 600:
                raise TimeoutError("Queue saturated")

            def send(worker):
                body = capacity.post(
                    nodes[worker],
                    capacity.BASE + "/sync/batches",
                    {"batch_id": str(uuid4()), "items": [envelope]},
                    headers,
                )
                assert UUID(body["employee_id"]) == person
                result = body["results"][0]
                assert result["client_event_id"] == local_id
                return result

            first = send(index % 2)
            received = time.monotonic()
            assert first["status"] == "pending_review"

            def verify_retry():
                before = time.monotonic()
                if before - released >= 600:
                    raise TimeoutError("Retry queue saturated")
                retry = send(1 - index % 2)
                retry_times[index] = time.monotonic() - before
                assert retry["status"] == "duplicate"
                for field in ("attendance_id", "event_id"):
                    assert first[field] == retry[field]

            row = (
                local_id,
                (person, UUID(first["event_id"]), UUID(first["attendance_id"])),
                started - released,
                received - started,
                received - released,
            )
            return row, verify_retry

        first_pass = os.getenv("FIRST_PASS") == "1"
        with ThreadPoolExecutor(capacity.CONCURRENCY) as pool:
            results = schedule(pool, enumerate(backlog), submit, first_pass=first_pass)
        drained = time.monotonic() - released
        final_load = os.getloadavg()[0]

    expected = {event_id: ids for event_id, ids, *_ in results}
    assert len(expected) == capacity.COUNT
    asyncio.run(capacity.reconcile(expected, seed["org"].id, tmp_path))
    with Redis.from_url(settings.redis_url, socket_timeout=3) as redis:
        keys = list(redis.scan_iter("ratelimit:attendance:sync:*"))
        assert len(keys) == len(expected) and set(redis.mget(keys)) == {b"2"}
    workers = [json.loads((tmp_path / f"{i}.json").read_text()) for i in range(2)]
    assert all(w["requests"] == len(expected) and 0 < w["peak"] <= 8 for w in workers)
    assert all(
        w["acquisitions"] == w["returned"] >= w["requests"]
        and w["sql_calls"] == w["completed"] > 0
        and w["opened"] >= 1
        for w in workers
    )
    assert all(duration is not None for duration in retry_times)
    p95 = p95_seconds(r[4] for r in results)
    print(
        json.dumps(
            {
                "registered": capacity.REGISTERED,
                "people": len(results),
                "retry_schedule": "after_first_pass" if first_pass else "inline",
                "unique_received": len(expected),
                "retries": len(results),
                "success_ratio": sum(r[4] <= 600 for r in results) / capacity.COUNT,
                "queue_p95_ms": capacity.p95([r[2] for r in results]),
                "api_p95_ms": capacity.p95([r[3] for r in results]),
                "retry_p95_ms": capacity.p95(retry_times),
                "sync_p95_ms": round(p95 * 1000, 1),
                "within_limits": p95 <= 60 and drained <= 600,
                "host_load_1m": [initial_load, final_load],
                "preparation_s": round(released - preparing, 3),
                "drain_with_retries_s": round(drained, 3),
                "redis_counters": len(keys),
                "workers": workers,
                "production_equivalent": False,
            }
        ),
        flush=True,
    )
    assert p95 <= 60 and drained <= 600


if __name__ == "__main__":
    if os.getenv("MOBILE_SYNC_HTTP") != "1" or os.getenv("APP_ENV") != "test":
        raise SystemExit("Disposable test only")
    serve(int(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]))
