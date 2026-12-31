"""Isolated, synthetic full-stack HTTP drill. Never accepts a host or credentials."""

import asyncio
import json
import os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from time import monotonic
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event as sql_event

from app.attendance.services import attendance_engine
from app.core import database
from app.core.config import get_settings
from app.core.exceptions import StorageUnavailableError
from tests import test_pilot_capacity as capacity
from tests.conftest import auth_headers
from tests.conftest import engine as fixture_engine
from tests.test_client_portal import _client_account


@pytest.mark.skipif(not os.getenv("FIXTURE_DB_MARKER"), reason="Disposable PostGIS required")
def test_mixed_capacity(client, seed, enrolled_employee, tmp_path, monkeypatch, request):
    # The isolated launcher verifies the random DB comment before creating any data.
    settings = get_settings()
    for flag in (
        "device_proofs_enabled",
        "device_registration_enabled",
        "biometric_enabled",
        "attendance_evidence_enabled",
    ):
        monkeypatch.setattr(settings, flag, True)
    monkeypatch.setattr(settings, "attendance_evidence_local_dir", str(tmp_path))
    monkeypatch.setattr(settings, "attendance_evidence_storage_backend", "local")
    extended = os.getenv("MIXED_CAPACITY_DRILL") == "1"
    sizes = (2, 4) * 10 if extended else (2, 4, 2)
    engine = fixture_engine
    if extended:
        # Only HTTP requests on TestClient's single event loop may share this pool.
        # Seeding and reconciliation keep NullPool across their asyncio.run calls.
        engine = database.engine
        assert engine.url == fixture_engine.url
        monkeypatch.setitem(client.app.dependency_overrides, database.get_db, database.get_db)
        request.addfinalizer(lambda: client.portal.call(engine.dispose))
    monkeypatch.setattr(capacity, "REGISTERED", 500)
    monkeypatch.setattr(capacity, "COUNT", sum(sizes))
    people = asyncio.run(capacity.workers(seed, enrolled_employee))
    site = enrolled_employee["office_id"]
    admin = auth_headers(client)
    portal, user = _client_account(client, seed, {"id": site}, "mixed-portal@example.com")
    capacity.post(
        client,
        "/api/v1/client-portal/admin/customers",
        {
            "name": "Synthetic",
            "code": "MIX",
            "user_ids": [user],
            "contracts": [
                {"office_id": site, "service_line": "security", "start_date": "2025-01-01"}
            ],
        },
        admin,
    )
    reads = [
        ("portal", "/api/v1/client-portal/overview", portal),
        ("dashboard", "/api/v1/admin/dashboard/summary?days=7", admin),
        ("export", "/api/v1/reports/attendance/export", admin),
    ]
    expected = {}
    timings = defaultdict(list)
    cycles = []

    async def outage(*args, **kwargs):
        raise StorageUnavailableError("Synthetic dependency outage")

    # Isolate SQL timings by HTTP request, never log parameters or SQL text.
    current = ContextVar("sql_profile", default=None)
    profiles = defaultdict(list)

    def before_sql(conn, cursor, statement, parameters, context, many):
        if current.get() is not None:
            context.started_for_profile = monotonic()

    def after_sql(conn, cursor, statement, parameters, context, many):
        if (sample := current.get()) is not None:
            sample.append(monotonic() - context.started_for_profile)

    def dispatch(job):
        sample = []
        token = current.set(sample)
        try:
            result = send(job)
            if result[0] in ("dashboard", "portal", "export"):
                profiles[result[0]].append(
                    {"queries": len(sample), "sql_ms": round(sum(sample) * 1000, 1)}
                )
            return result
        finally:
            current.reset(token)

    def send(job):
        kind, path, headers, payload = job
        started = monotonic()
        response = (
            client.post(path, headers=headers, json=payload)
            if payload
            else client.get(path, headers=headers)
        )
        return kind, response, monotonic() - started

    sql_event.listen(engine.sync_engine, "before_cursor_execute", before_sql)
    request.addfinalizer(
        lambda: sql_event.remove(engine.sync_engine, "before_cursor_execute", before_sql)
    )
    sql_event.listen(engine.sync_engine, "after_cursor_execute", after_sql)
    request.addfinalizer(
        lambda: sql_event.remove(engine.sync_engine, "after_cursor_execute", after_sql)
    )
    with ThreadPoolExecutor(max_workers=7) as pool:
        backlog = list(pool.map(lambda row: capacity.prepare(client, seed, row), people.items()))
        for cycle, size in enumerate(sizes):
            cohort = backlog[:size]
            backlog = backlog[size:]
            jobs = []
            for i, (_, _, headers, envelope) in enumerate(cohort):
                if i % 2 == 0:
                    data = json.loads(envelope["signed_capture"])
                    del data["event_type"]
                    jobs.append(("online", capacity.BASE + "/check-in", headers, data))
                else:
                    jobs.append(
                        (
                            "offline",
                            capacity.BASE + "/sync/batches",
                            headers,
                            {"batch_id": str(uuid4()), "items": [envelope]},
                        )
                    )
            before = len(expected)
            asyncio.run(capacity.reconcile(expected, seed["org"].id, tmp_path))
            if cycle == 1:
                with monkeypatch.context() as patch:
                    patch.setattr(attendance_engine, "create_attendance_evidence", outage)
                    failed = list(pool.map(dispatch, jobs))
                    assert all(response.status_code == 503 for _, response, _ in failed), [
                        r.status_code for _, r, _ in failed
                    ]
                asyncio.run(capacity.reconcile(expected, seed["org"].id, tmp_path))
            mixed = jobs + [(name, path, h, None) for name, path, h in reads]
            results = list(pool.map(dispatch, mixed))
            statuses = [r.status_code for _, r, _ in results]
            assert all(code in (200, 201) for code in statuses), statuses
            for i, (kind, response, elapsed) in enumerate(results):
                timings[kind].append(elapsed)
                if i >= size:
                    continue
                employee, event, _, _ = cohort[i]
                receipt = response.json()
                if kind == "offline":
                    receipt = receipt["results"][0]
                    assert receipt["status"] == "pending_review"
                expected[event] = (
                    employee,
                    UUID(receipt["event_id"]),
                    UUID(receipt["attendance_id"]),
                )
            for i, (kind, response, elapsed) in enumerate(pool.map(dispatch, jobs)):
                assert response.status_code in (200, 201), response.status_code
                receipt = response.json()
                if kind == "offline":
                    receipt = receipt["results"][0]
                assert UUID(receipt["event_id"]) == expected[cohort[i][1]][1]
                timings["retry"].append(elapsed)
            asyncio.run(capacity.reconcile(expected, seed["org"].id, tmp_path))
            assert len(expected) == before + size
            cycles.append(
                {
                    "concurrent": len(mixed),
                    "before": before,
                    "after": len(expected),
                    "injected_503": size if cycle == 1 else 0,
                    "unexpected_errors": 0,
                    "p95_ms": capacity.p95([elapsed for _, _, elapsed in results]),
                }
            )
    report = {
        "sql": profiles,
        "query_counts": {
            kind: sorted({row["queries"] for row in samples}) for kind, samples in profiles.items()
        },
        "pool": type(engine.sync_engine.pool).__name__,
        "registered": capacity.REGISTERED,
        "active_writers": sum(sizes),
        "cycles": cycles,
        "by_route": {
            kind: {
                "n": len(values),
                "p95_ms": capacity.p95(values),
                "max_ms": round(max(values) * 1000, 1),
            }
            for kind, values in timings.items()
        },
    }
    targets = {"dashboard": 1000, "export": 1000, "portal": 1000, "online": 5000, "offline": 5000}
    report["above_target"] = [
        route for route, limit in targets.items() if report["by_route"][route]["p95_ms"] > limit
    ]
    print("MIXED_CAPACITY", json.dumps(report, sort_keys=True))
    if extended:
        assert len(expected) == sum(sizes)
        assert engine.pool.checkedout() == 0
        assert not report["above_target"], report["above_target"]
