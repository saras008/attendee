"""Opt-in burst drill, only through the disposable PostGIS test launcher."""

import asyncio
import base64
import hashlib
import json
import os
import resource
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from time import monotonic, process_time
from uuid import UUID, uuid4

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from sqlalchemy import event as sql_event
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.biometrics.workers.inference import get_inference_executor
from app.core import database
from app.core.config import get_settings
from app.core.pool_limits import api_limits
from app.models.entities import (
    AttendanceEvent,
    AttendanceEvidenceArtifact,
    AttendancePolicy,
    AttendanceRecord,
    Employee,
    EmployeeOffice,
    User,
    UserRole,
)
from scripts.scale_mobile import p95_seconds, schedule
from tests.biometric_fixtures import frames_for
from tests.conftest import ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL, _enroll_active_template, engine
from tests.test_device_proofs import LOGIN, installation, sign

BASE = "/api/v1/attendance"
REGISTERED = int(os.getenv("SCALE_ACCOUNTS", "50"))
COUNT = {50: 50, 1000: 300, 5000: 1500, 10000: 3000}[REGISTERED]
CONCURRENCY = 8


async def workers(seed, first):
    org = seed["org"].id
    people = {EMPLOYEE_FIXTURE_EMAIL: UUID(first["employee_id"])}
    async with AsyncSession(engine) as db:
        await db.execute(
            update(AttendancePolicy)
            .where(AttendancePolicy.organization_id == org)
            .values(allow_offline_submission=True)
        )
        users, employees = [], []
        for i in range(1, REGISTERED):
            email = f"capacity{i}@example.com"
            user = User(
                id=uuid4(),
                organization_id=org,
                email=email,
                full_name=f"Worker {i}",
                password_hash=seed["admin"].password_hash,
                is_active=True,
            )
            db.add(user)
            users.append(user)
            db.add(
                UserRole(user_id=user.id, role_id=seed["roles"]["employee"].id, organization_id=org)
            )
            person = Employee(
                id=uuid4(),
                organization_id=org,
                email=email,
                employee_number=f"LOAD-{i}",
                full_name=user.full_name,
                user_id=user.id,
            )
            db.add(person)
            employees.append(person)
            db.add(
                EmployeeOffice(
                    employee_id=person.id,
                    office_id=UUID(first["office_id"]),
                    organization_id=org,
                    is_primary=True,
                )
            )
            if i < COUNT:
                people[email] = person.id
            if i % 250 == 0 or i == REGISTERED - 1:
                await db.flush(users)
                await db.flush(employees)
                await db.flush()
                users.clear()
                employees.clear()
        await db.commit()
        assert (
            await db.scalar(
                select(func.count())
                .select_from(Employee)
                .where(Employee.organization_id == org, Employee.user_id.is_not(None))
            )
            == REGISTERED
        )
    return people


def post(client, path, payload, headers=None):
    response = client.post(path, json=payload, headers=headers)
    if response.status_code not in (200, 201):
        raise AssertionError(f"capacity drill stopped at {path}, HTTP {response.status_code}")
    return response.json()


def prepare(client, seed, person):
    email, employee_id = person
    if email != EMPLOYEE_FIXTURE_EMAIL:
        client.portal.call(_enroll_active_template, seed, employee_id)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)
    credentials = {"email": email, "password": ADMIN_PASSWORD, "installation": device}
    device["proof"] = sign(key, post(client, LOGIN, credentials))
    token = post(client, LOGIN, credentials)["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    session = post(client, BASE + "/sessions", {"event_type": "check_in"}, headers)
    grant = session["offline_grant_id"]
    assert grant
    challenge = session["challenge_type"]
    event = str(uuid4())
    body = json.dumps(
        {
            "session_id": session["id"],
            "session_token": session["session_token"],
            "event_type": "check_in",
            "client_event_id": event,
            "idempotency_key": str(uuid4()),
            "latitude": -6.2,
            "longitude": 106.8,
            "gps_accuracy_meters": 10,
            "device_timestamp": datetime.now(UTC).isoformat(),
            "biometric_evidence": {
                "session_token": session["verification_session_token"],
                "nonce": session["nonce"],
                "challenge_response": challenge,
                "frames": frames_for(challenge),
            },
        }
    )
    digest = hashlib.sha256(body.encode()).hexdigest()
    message = f"smart-attendance/v1/offline/{grant}/{digest}".encode()
    signature = key.sign(message, ec.ECDSA(hashes.SHA256()))
    envelope = {
        "grant_id": grant,
        "signed_capture": body,
        "signature": base64.b64encode(signature).decode(),
    }
    return employee_id, event, headers, envelope


async def reconcile(expected, org, directory):
    async with AsyncSession(engine) as db:
        events = (await db.scalars(select(AttendanceEvent))).all()
        records = (await db.scalars(select(AttendanceRecord))).all()
        photos = (await db.scalars(select(AttendanceEvidenceArtifact))).all()
        assert len(events) == len(records) == len(photos) == len(expected)
        assert {row.client_event_id for row in events} == set(expected)
        assert {row.id for row in records} == {row.attendance_record_id for row in events}
        by_event = {p.attendance_event_id: p for p in photos}
        assert len({photo.storage_key for photo in photos}) == len(expected)
        for row in events:
            person, event_id, record_id = expected[row.client_event_id]
            photo = by_event[row.id]
            assert row.organization_id == photo.organization_id == org
            assert row.employee_id == photo.employee_id == person
            assert (
                row.id == event_id
                and row.attendance_record_id == photo.attendance_record_id == record_id
            )
            assert row.biometric_verification_id and row.gps_accuracy_meters == 10
            path = (directory / photo.storage_key).resolve()
            assert path.is_relative_to(directory.resolve())
            assert hashlib.sha256(path.read_bytes()).hexdigest() == photo.sha256


def p95(values):
    return round(p95_seconds(values) * 1000, 1)


@pytest.fixture
def request_pool(client, monkeypatch):
    pooled = os.getenv("CAPACITY_POOL") == "1"
    pool = database.engine if pooled else engine
    active = 0
    if pooled:
        # Keep setup/reconciliation on the separate NullPool fixture engine.
        # Only the TestClient portal loop may use the API pool.
        limits, _ = api_limits({}, cluster=True)
        assert api_limits(os.environ, cluster=False)[0] == limits
        assert pool.url == engine.url
        assert pool.pool.size() == limits["pool_size"] == CONCURRENCY
        assert database._limits == limits
        compose = Path("docker-compose.cluster.yml").read_text()
        for key in ("DB_POOL_SIZE", "DB_MAX_OVERFLOW", "DB_POOL_TIMEOUT_SECONDS"):
            assert f"{key}: ${{{key}:-{os.environ[key]}}}" in compose
        monkeypatch.setitem(client.app.dependency_overrides, database.get_db, database.get_db)
    counters = {"connections": 0, "checkouts": 0, "peak": 0, "sql_calls": 0}

    @sql_event.listens_for(pool.sync_engine, "connect")
    def connected(*_):
        counters["connections"] += 1

    @sql_event.listens_for(pool.sync_engine, "checkout")
    def checkout(*_):
        nonlocal active
        active += 1
        counters["checkouts"] += 1
        counters["peak"] = max(counters["peak"], active)

    @sql_event.listens_for(pool.sync_engine, "checkin")
    def checkin(*_):
        nonlocal active
        active -= 1

    @sql_event.listens_for(pool.sync_engine, "before_cursor_execute")
    def query(*_):
        counters["sql_calls"] += 1

    try:
        yield counters
        assert active == 0
        if pooled:
            assert pool.pool.checkedout() == 0
            assert 0 < counters["peak"] <= limits["pool_size"]
    finally:
        for name, callback in (
            ("connect", connected), ("checkout", checkout), ("checkin", checkin),
            ("before_cursor_execute", query)
        ):
            sql_event.remove(pool.sync_engine, name, callback)
        if pooled:
            client.portal.call(pool.dispose)


@pytest.mark.skipif(
    os.getenv("PILOT_CAPACITY") != "1", reason="Run scripts/test-isolated.sh --pilot-capacity"
)
def test_pilot_capacity(seed, client, enrolled_employee, tmp_path, monkeypatch, request_pool):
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
    if REGISTERED > 50:
        assert settings.access_token_expire_minutes == 1440 and settings.biometric_isolated_threads
    preparing = monotonic()
    people = asyncio.run(workers(seed, enrolled_employee))
    print(f"Prepared {REGISTERED} accounts, starting {COUNT} signed sessions", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        backlog = list(pool.map(lambda row: prepare(client, seed, row), people.items()))

    executor = get_inference_executor()
    run = executor.run
    inflight = peak = 0
    times = []

    async def monitor(function, *args, **kwargs):
        nonlocal inflight, peak
        before = monotonic()
        inflight += 1
        peak = max(peak, inflight)
        try:
            return await run(function, *args, **kwargs)
        finally:
            inflight -= 1
            times.append(monotonic() - before)

    monkeypatch.setattr(executor, "run", monitor)
    print(f"Releasing {COUNT} signed events", flush=True)
    request_pool.update(sql_calls=0, peak=0, checkouts=0, connections=0)
    load_start = os.getloadavg()[0]
    cpu_start = process_time()
    released = monotonic()

    def send(item):
        person, event, headers, envelope = item
        started = monotonic()
        if started - released >= 600:
            return None  # Saturated. Drain only requests already in flight.

        def sync():
            result = post(
                client,
                BASE + "/sync/batches",
                {"batch_id": str(uuid4()), "items": [envelope]},
                headers,
            )
            assert UUID(result["employee_id"]) == person
            receipt = result["results"][0]
            assert receipt["client_event_id"] == event
            return receipt

        first = sync()
        accepted = monotonic()
        assert first["status"] == "pending_review"

        def verify_retry():
            retry = sync()
            assert retry["status"] == "duplicate"
            assert (
                retry["event_id"] == first["event_id"]
                and retry["attendance_id"] == first["attendance_id"]
            )

        row = (
            event,
            (person, UUID(first["event_id"]), UUID(first["attendance_id"])),
            started - released,
            accepted - started,
            accepted - released,
        )
        return row, verify_retry

    first_pass = os.getenv("FIRST_PASS") == "1"
    with ThreadPoolExecutor(max_workers=CONCURRENCY) as pool:
        results = schedule(pool, backlog, send, first_pass=first_pass)
    drained = monotonic() - released
    cpu = process_time() - cpu_start
    # Reconciliation uses the fixture engine. Freeze counts before it runs.
    burst = request_pool.copy()
    load_end = os.getloadavg()[0]
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    expected = {row[0]: row[1] for row in results}
    asyncio.run(reconcile(expected, seed["org"].id, tmp_path))
    assert times
    print(
        json.dumps(
            {
                "registered": REGISTERED,
                "burst_pool": burst if os.getenv("CAPACITY_POOL") == "1" else None,
                "database_activity": burst,
                "host_load_1m": [load_start, load_end],
                "retry_schedule": "after_first_pass" if first_pass else "inline",
                "preparation_s": round(released - preparing, 3),
                "fixture_access_minutes": settings.access_token_expire_minutes,
                "people": COUNT,
                "success_ratio": sum(row[4] <= 600 for row in results) / COUNT,
                "not_started": COUNT - len(results),
                "drain_with_retries_s": round(drained, 3),
                "process_cpu_s": round(cpu, 3),
                "process_peak_rss_mib": round(
                    rss / (1024**2 if sys.platform == "darwin" else 1024), 2
                ),
                "isolated_face_threads": settings.biometric_isolated_threads,
                "unique_received": len(expected),
                "retries": len(results),
                "concurrency": CONCURRENCY,
                "queue_p95_ms": p95([row[2] for row in results]),
                "api_p95_ms": p95([row[3] for row in results]),
                "sync_p95_ms": p95([row[4] for row in results]) if len(results) == COUNT else None,
                "accepted_p95_ms": p95([row[4] for row in results]),
                "sync_max_ms": round(max(row[4] for row in results) * 1000, 1),
                "inference_jobs": len(times),
                "inference_peak_outstanding": peak,
                "inference_limit": settings.biometric_inference_concurrency,
                "inference_p95_ms": p95(times),
            }
        )
    )
    assert len(expected) == COUNT, "Saturation: queue exceeded ten minutes"
    assert p95_seconds(row[4] for row in results) <= 60 and drained <= 600
