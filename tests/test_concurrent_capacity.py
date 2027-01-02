"""Opt-in 1000 connection drill, only on the launcher's fresh PostGIS."""

import asyncio
import json
import math
import os
import socket
import subprocess
import sys
import time
from collections import Counter
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import insert, text

from app.core.security import create_access_token
from app.models.entities import (
    AttendanceRecord,
    ClientCompany,
    ClientCompanyUser,
    ClientServiceContract,
    Employee,
    EmployeeOffice,
    User,
    UserRole,
)
from tests.conftest import engine

PATHS = {
    "history": "/attendance/records/me",
    "dashboard": "/admin/dashboard/summary?days=7",
    "portal": "/client-portal/overview",
}


async def populate(seed, site):
    org = seed["org"].id
    now = datetime.now(UTC)
    company = uuid4()
    users, grants, staff, offices, viewers, jobs = [], [], [], [], [], []
    for i in range(1000):
        uid = uuid4()
        # Each adjacent pair goes to opposite servers. Rotate portal placement.
        slot = (i % 10 + i // 10) % 10
        kind, role = (
            ("history", "employee")
            if slot < 7
            else ("dashboard", "super_admin")
            if slot < 9
            else ("portal", "client_viewer")
        )
        users.append(
            {
                "id": uid,
                "organization_id": org,
                "email": f"load{i}@example.test",
                "full_name": f"Test {i}",
                "password_hash": seed["admin"].password_hash,
            }
        )
        grants.append({"user_id": uid, "role_id": seed["roles"][role].id, "organization_id": org})
        if kind == "history":
            eid = uuid4()
            staff.append(
                {
                    "id": eid,
                    "user_id": uid,
                    "organization_id": org,
                    "employee_number": f"PERF-{i}",
                    "full_name": f"Test {i}",
                    "email": users[-1]["email"],
                }
            )
            offices.append(
                {"organization_id": org, "office_id": site, "employee_id": eid, "is_primary": True}
            )
        elif kind == "portal":
            viewers.append({"organization_id": org, "client_company_id": company, "user_id": uid})
        token = create_access_token(str(uid))
        jobs.append(
            (
                kind,
                (
                    f"GET /api/v1{PATHS[kind]} HTTP/1.1\r\nHost: localhost\r\n"
                    f"Authorization: Bearer {token}\r\nConnection: close\r\n\r\n"
                ).encode(),
            )
        )
    async with engine.begin() as db:
        for table, rows in (
            (User, users),
            (UserRole, grants),
            (Employee, staff),
            (EmployeeOffice, offices),
        ):
            await db.execute(insert(table), rows)
        await db.execute(
            insert(ClientCompany),
            {"id": company, "organization_id": org, "name": "Synthetic", "code": "PERF"},
        )
        await db.execute(insert(ClientCompanyUser), viewers)
        await db.execute(
            insert(ClientServiceContract),
            {
                "organization_id": org,
                "client_company_id": company,
                "office_id": site,
                "service_line": "security",
                "start_date": now.date() - timedelta(days=30),
            },
        )
        for day in range(7):
            at = now - timedelta(days=day)
            await db.execute(
                insert(AttendanceRecord),
                [
                    {
                        "employee_id": e["id"],
                        "organization_id": org,
                        "office_id": site,
                        "attendance_date": at.date(),
                        "occurred_at": at,
                        "actual_check_in": at,
                        "actual_check_out": at + timedelta(hours=1),
                        "attendance_type": "check_in",
                        "status": "accepted",
                        "service_line_at_entry": "security",
                        "idempotency_key": str(uuid4()),
                    }
                    for e in staff
                ],
            )
        for table in (User, Employee, UserRole, EmployeeOffice, AttendanceRecord):
            await db.execute(text("ANALYZE " + table.__tablename__))
    return jobs


def serve(fd, metrics):
    import resource
    from contextvars import ContextVar

    import uvicorn
    from sqlalchemy import event

    from app.core.database import engine as pool
    from app.main import app

    active = peak = connections = requests = 0
    start = cpu = 0
    last_entry = first_done = 0
    arrivals = ContextVar("arrivals", default=None)
    checkout_ms = []
    waits = []
    queries = []
    # Wrap only this disposable worker's SQLAlchemy queue. Exclude pre-ping,
    # TCP creation, auth work and connection reset from the queue timer.
    queue = pool.pool._pool
    original_get = queue.get

    def timed_get(*args, **kwargs):
        before = time.monotonic()
        try:
            return original_get(*args, **kwargs)
        finally:
            if arrivals.get() is not None:
                waits.append((time.monotonic() - before) * 1000)

    queue.get = timed_get

    @event.listens_for(pool.sync_engine, "before_cursor_execute")
    def query_start(conn, cursor, statement, params, context, many):
        context.capacity_started = time.monotonic()

    @event.listens_for(pool.sync_engine, "after_cursor_execute")
    def query_done(conn, cursor, statement, params, context, many):
        queries.append((time.monotonic() - context.capacity_started) * 1000)

    def p95(samples):
        return round(sorted(samples)[math.ceil(len(samples) * 0.95) - 1], 2) if samples else None

    @event.listens_for(pool.sync_engine, "checkout")
    def on_checkout(*args):
        nonlocal connections
        connections = max(connections, pool.pool.checkedout())
        state = arrivals.get()
        if state:
            checkout_ms.append((time.monotonic() - state.pop()) * 1000)

    async def measured(scope, receive, send):
        nonlocal active, peak, connections, start, cpu, last_entry, first_done, requests
        if scope.get("path") == "/health/live":
            return await app(scope, receive, send)
        if not active:
            start = time.monotonic()
            cpu = time.process_time()
            peak = connections = requests = 0
            checkout_ms.clear()
            waits.clear()
            queries.clear()
            first_done = 0
        last_entry = time.monotonic_ns()
        token = arrivals.set([time.monotonic()])
        active += 1
        requests += 1
        peak = max(active, peak)
        try:
            await app(scope, receive, send)
        finally:
            first_done = first_done or time.monotonic_ns()
            arrivals.reset(token)
            active -= 1
            if not active:
                rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
                metrics.write_text(
                    json.dumps(
                        {
                            "peak": peak,
                            "requests": requests,
                            "last_entry_ns": last_entry,
                            "first_done_ns": first_done,
                            "pool_peak": connections,
                            "checkouts": len(checkout_ms),
                            "first_checkout_p95_ms": p95(checkout_ms),
                            "queue_p95_ms": p95(waits),
                            "statement_p95_ms": p95(queries),
                            "statements": len(queries),
                            "cpu_seconds": round(time.process_time() - cpu, 2),
                            "elapsed": round(time.monotonic() - start, 2),
                            "rss_mib": round(
                                rss / (1024**2 if sys.platform == "darwin" else 1024), 1
                            ),
                        }
                    )
                )

    server = uvicorn.Server(
        uvicorn.Config(
            measured,
            lifespan="off",
            access_log=False,
            log_level="critical",
            backlog=2048,
            timeout_keep_alive=60,
        )
    )
    metrics.with_suffix(".ready").touch()
    server.run(sockets=[socket.socket(fileno=fd)])


def db_usage():
    data = subprocess.check_output(
        [
            "docker",
            "exec",
            os.environ["CAPACITY_CID"],
            "sh",
            "-ec",
            "awk '/^usage_usec / {print $2}' /sys/fs/cgroup/cpu.stat; cat /sys/fs/cgroup/memory.peak",
        ],
        text=True,
        timeout=10,
    )
    return tuple(map(int, data.split()))


async def warm_connection(reader, writer):
    writer.write(b"GET /health/live HTTP/1.1\r\nHost: localhost\r\n\r\n")
    async with asyncio.timeout(10):
        headers = await reader.readuntil(b"\r\n\r\n")
        assert headers.startswith(b"HTTP/1.1 200 ")
        length = next(
            int(h.split(b":", 1)[1])
            for h in headers.lower().splitlines()
            if h.startswith(b"content-length:")
        )
        assert json.loads(await reader.readexactly(length)) == {"status": "alive"}


async def burst(ports, jobs, tls=None, warm=False):
    streams = []
    try:
        for i in range(0, len(jobs), 50):
            offset = len(streams)
            streams.extend(
                await asyncio.gather(
                    *(
                        asyncio.open_connection("127.0.0.1", ports[j % len(ports)], ssl=tls)
                        for j in range(i, min(i + 50, len(jobs)))
                    )
                )
            )
            if warm:
                await asyncio.gather(*(warm_connection(*s) for s in streams[offset:]))
        await asyncio.sleep(0.2)
        db_cpu, _ = db_usage()
        cpu = time.process_time()
        start = time.monotonic()
        for (_, payload), (_, writer) in zip(jobs, streams, strict=True):
            writer.write(payload)
        dispatch = time.monotonic() - start

        async def read(kind, reader):
            try:
                payload = await asyncio.wait_for(reader.read(), 90)
                status = int(payload.split(b" ", 2)[1])
                if status == 200:
                    parsed = json.loads(payload.partition(b"\r\n\r\n")[2])
                    if kind == "history" and parsed.get("total") != 7:
                        status = -1
            except (OSError, TimeoutError, ValueError, IndexError):
                status = 0
            return kind, status, time.monotonic() - start

        samples = await asyncio.gather(
            *(read(kind, reader) for (kind, _), (reader, _) in zip(jobs, streams, strict=True))
        )
        elapsed = time.monotonic() - start
        generator_cpu = time.process_time() - cpu
        used, peak = db_usage()

        def stats(rows):
            data = sorted(t for _, status, t in rows if status == 200)
            return {
                "statuses": dict(Counter(status for _, status, _ in rows)),
                **{
                    f"p{n}_ms": round(1000 * data[math.ceil(len(data) * n / 100) - 1], 1)
                    if data
                    else None
                    for n in (50, 95, 99)
                },
            }

        return {
            "concurrent": len(streams),
            "dispatch_ms": round(dispatch * 1000, 1),
            "elapsed_s": round(elapsed, 2),
            "generator_cpu_s": round(generator_cpu, 2),
            "db_cpu_s": round((used - db_cpu) / 1e6, 2),
            "db_peak_mib": round(peak / 1024**2, 1),
            "success_rps": round(sum(s == 200 for _, s, _ in samples) / elapsed, 2),
            "all": stats(samples),
            "routes": {k: stats([r for r in samples if r[0] == k]) for k in PATHS},
        }
    finally:
        for _, writer in streams:
            writer.close()


def stop(proc):
    proc.terminate()
    try:
        proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


@pytest.mark.skipif(
    not os.getenv("CAPACITY_CID") or not os.getenv("FIXTURE_DB_MARKER"),
    reason="Disposable HTTP drill only",
)
def test_concurrent_capacity(seed, employee, tmp_path):
    jobs = asyncio.run(populate(seed, UUID(employee["office_id"])))
    processes = 2 * int(os.getenv("API_WORKERS", "1"))
    ports = []
    files = []
    profile = os.getenv("CAPACITY_TIERS")
    with ExitStack() as stack:
        api_env = os.environ.copy()
        if profile == "pgbouncer":
            from tests.pgbouncer_fixture import proxy

            api_env["DATABASE_URL"] = stack.enter_context(proxy(os.environ, size=16))
        workers = []
        for i in range(processes):
            sock = stack.enter_context(socket.socket())
            sock.bind(("127.0.0.1", 0))
            sock.listen(2048)
            ports.append(sock.getsockname()[1])
            files.append(tmp_path / f"node{i}.json")
            proc = subprocess.Popen(
                [
                    sys.executable,
                    "-m",
                    "tests.test_concurrent_capacity",
                    str(sock.fileno()),
                    str(files[-1]),
                ],
                pass_fds=(sock.fileno(),),
                env=api_env,
            )
            workers.append(proc)
            stack.callback(stop, proc)
            sock.close()
        for _ in range(600):
            if all(f.with_suffix(".ready").exists() for f in files):
                break
            time.sleep(0.1)
        else:
            pytest.fail("API processes did not start")
        levels = (100, 250, 500, 750, 1000)
        # First 100 opens all worker pools. Use the same sequence for every variant.
        waves = (20, 100, *levels, *levels) if profile else (20, 100, 1000, 1000)
        breaches = []
        invalid = []
        cache = None
        tls = None
        native = profile in ("native", "native6")
        if native:
            from tests.capacity_haproxy import proxy as tls_proxy
            from tests.capacity_haproxy import wait_members

            ports, tls, proxy_id = stack.enter_context(tls_proxy(tmp_path, ports))
            waves = (*waves, 1000, 1000)
        elif profile in ("lb", "lb6", "lb8"):
            from tests.capacity_tls import balancer

            ports, tls = stack.enter_context(balancer(tmp_path, ports))
        if tls or profile in ("redis", "compact", "tuned", "wide"):
            from redis import Redis

            cache = Redis.from_url(os.environ["REDIS_URL"], socket_timeout=2)
            stack.callback(cache.close)
            assert cache.ping()
        for wave, count in enumerate(waves):
            degraded = native and wave >= 2 + 2 * len(levels)
            if degraded and wave == 2 + 2 * len(levels):
                started = time.monotonic()
                for worker in workers[1::2]:
                    worker.terminate()
                wait_members(proxy_id, {f"worker{i}" for i in range(0, processes, 2)})
                convergence_ms = round((time.monotonic() - started) * 1000)
            live_files = files[::2] if degraded else files
            for file in live_files:
                file.unlink(missing_ok=True)
            if cache:
                before = cache.info("stats")
            report = asyncio.run(burst(ports, jobs[:count], tls, warm=native))
            if cache:
                after = cache.info("stats")
                report["redis"] = {
                    k: after[k] - before[k] for k in ("keyspace_hits", "keyspace_misses")
                }
            for _ in range(100):
                if all(f.exists() and f.stat().st_size for f in live_files):
                    break
                time.sleep(0.05)
            report["workers_per_host"] = processes // 2
            report["nodes"] = [json.loads(file.read_text()) for file in live_files]
            nodes = report["nodes"]
            if tls:
                # The proxy alternates logical servers, then workers on each server.
                report["server_requests"] = [
                    sum(n["requests"] for n in nodes[i::2]) for i in (0, 1)
                ]
                if degraded:
                    report["server_requests"] = [sum(n["requests"] for n in nodes), 0]
                    report["convergence_ms"] = convergence_ms
            report["profile"] = profile or "legacy"
            report["round"] = 0 if wave < 2 else (wave - 2) // len(levels) + 1
            if degraded:
                report["round"] = wave - 2 * len(levels) - 1
            report["stage"] = "single" if degraded else "both"
            expected = [count, 0] if degraded else [count // 2] * 2
            report["overlap"] = (
                max(n.pop("last_entry_ns") for n in nodes)
                <= min(n.pop("first_done_ns") for n in nodes)
                and sum(n["peak"] for n in nodes) == count
            )
            report["meets_target"] = (
                report["overlap"]
                and (not tls or report["server_requests"] == expected)
                and all(
                    route["p95_ms"] is not None and route["p95_ms"] <= 1000
                    for route in report["routes"].values()
                )
                and report["all"]["statuses"] == {200: count}
            )
            print("HTTP_CAPACITY", json.dumps(report), flush=True)
            if wave >= 2 and not report["meets_target"]:
                breaches.append((report["stage"], report["round"], count))
            if report["all"]["statuses"] != {200: count} or (
                count == 1000 and not report["overlap"]
            ):
                invalid.append((wave, count))
        if profile:
            print(
                "TIER_VERDICT",
                json.dumps(
                    {
                        "profile": profile,
                        "breaches": breaches,
                        "passed": not breaches and not invalid,
                    }
                ),
            )
        assert not invalid, invalid
        if native:
            assert not breaches, breaches


if __name__ == "__main__":
    from pathlib import Path

    serve(int(sys.argv[1]), Path(sys.argv[2]))
