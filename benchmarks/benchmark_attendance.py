"""Local benchmark for Phase 4 attendance calculation and PostGIS geofencing.

This is a throughput/latency benchmark only. It does not measure biometric
accuracy, end-to-end HTTP latency, or multi-user database contention.

All temporary database rows are inserted inside a transaction that is always
rolled back. Point DATABASE_URL at a disposable migrated database, for example
``attendance_migtest``.
"""

from __future__ import annotations

import base64
import json
import os
import platform
import random
import statistics
import sys
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Use inert local values so this script does not depend on a deployment .env file.
os.environ.setdefault("SECRET_KEY", "benchmark-only-secret-key-not-for-deployment")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://benchmark:benchmark@localhost:5432/benchmark")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "Benchmark-Only-Password-123!")
os.environ.setdefault(
    "BIOMETRIC_ENCRYPTION_KEYS_JSON",
    json.dumps({"bench": base64.b64encode(bytes(range(32))).decode("ascii")}),
)
os.environ.setdefault("BIOMETRIC_ACTIVE_KEY_VERSION", "bench")
os.environ.setdefault("BIOMETRIC_REQUIRE_ONNX_MODELS", "false")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.attendance.contracts import WorkWindow  # noqa: E402
from app.attendance.services.calculator import calculate  # noqa: E402
from app.attendance.services.geofence import validate_geofence  # noqa: E402
from app.models.entities import Office, Organization  # noqa: E402

UTC = timezone.utc
CALCULATION_ITERATIONS = 1000
GEOFENCE_ITERATIONS = 1000
WARMUP = 50
OFFICE_LAT = -6.2088
OFFICE_LON = 106.8456


def _percentile(values: list[float], percentile: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * percentile))))
    return round(ordered[index], 3)


def _summarize(samples_ms: list[float]) -> dict:
    mean = statistics.fmean(samples_ms)
    return {
        "iterations": len(samples_ms),
        "mean_ms": round(mean, 3),
        "median_ms": round(statistics.median(samples_ms), 3),
        "p95_ms": _percentile(samples_ms, 0.95),
        "min_ms": round(min(samples_ms), 3),
        "max_ms": round(max(samples_ms), 3),
        "ops_per_second": round(1000.0 / mean, 2) if mean else None,
    }


def _work_windows(count: int) -> list[tuple[WorkWindow, datetime, datetime]]:
    """Build deterministic fixed, rotating, flexible, and overnight cases."""
    base_day = datetime(2026, 11, 23, tzinfo=UTC)
    cases: list[tuple[WorkWindow, datetime, datetime]] = []
    for index in range(count):
        kind = ("fixed", "rotating", "flexible")[index % 3]
        start = base_day + timedelta(hours=index % 8)
        overnight = index % 7 == 0
        end = start + timedelta(hours=10 if overnight else 8)
        core_start = start + timedelta(hours=1)
        core_end = end - timedelta(hours=1)
        window = WorkWindow(
            organization_id=uuid.uuid4(),
            employee_id=uuid.uuid4(),
            workday=start.date(),
            timezone="UTC",
            schedule_id=uuid.uuid4(),
            shift_id=uuid.uuid4(),
            kind=kind,
            is_working_day=True,
            non_work_reason=None,
            scheduled_start=start,
            scheduled_end=end,
            core_start=core_start,
            core_end=core_end,
            window_start=start - timedelta(hours=2),
            window_end=end + timedelta(hours=2),
            required_minutes=600 if overnight else 480,
            break_minutes=30,
            grace_minutes=5,
        )
        check_in = start + timedelta(minutes=(index % 17) - 2)
        check_out = end + timedelta(minutes=(index % 11) - 1)
        cases.append((window, check_in, check_out))
    return cases


def _benchmark_calculations() -> tuple[dict, dict[str, int]]:
    cases = _work_windows(CALCULATION_ITERATIONS)
    breaks = lambda window: [  # noqa: E731 - local helper keeps the loop explicit
        (
            window.scheduled_start + timedelta(hours=4),
            window.scheduled_start + timedelta(hours=4, minutes=30),
        )
    ]
    policy = {
        "grace_minutes": 5,
        "overtime_enabled": True,
        "overtime_minimum_minutes": 0,
        "maximum_break_minutes": 60,
        "maximum_daily_work_minutes": 12 * 60,
    }

    for window, check_in, check_out in cases[:WARMUP]:
        calculate(
            window,
            check_in=check_in,
            check_out=check_out,
            breaks=breaks(window),
            policy=policy,
        )

    samples_ms: list[float] = []
    statuses: dict[str, int] = {}
    for window, check_in, check_out in cases:
        started = time.perf_counter()
        result = calculate(
            window,
            check_in=check_in,
            check_out=check_out,
            breaks=breaks(window),
            policy=policy,
        )
        samples_ms.append((time.perf_counter() - started) * 1000.0)
        statuses[result.attendance_status] = statuses.get(result.attendance_status, 0) + 1
    return _summarize(samples_ms), statuses


async def _geofence_samples(db: AsyncSession) -> tuple[list[float], dict[str, int]]:
    organization = Organization(
        id=uuid.uuid4(),
        name="Benchmark Organization",
        code=f"bench-org-{uuid.uuid4().hex[:12]}",
        timezone="UTC",
        status="active",
    )
    office = Office(
        id=uuid.uuid4(),
        organization_id=organization.id,
        name="Benchmark Office",
        code=f"bench-office-{uuid.uuid4().hex[:12]}",
        latitude=OFFICE_LAT,
        longitude=OFFICE_LON,
        geofence_radius=100,
        geofence_override_enabled=False,
        timezone="UTC",
        status="active",
    )
    db.add(organization)
    await db.flush()
    db.add(office)
    await db.flush()

    now = datetime.now(UTC)
    policy = {"geofence_required": True, "geofence_radius_meters": 100}
    rng = random.Random(20261126)

    async def one_check() -> str:
        # Degrees are used only to generate nearby client evidence; PostGIS
        # computes the authoritative distance with ST_Distance/ST_DWithin.
        latitude = OFFICE_LAT + rng.uniform(-0.002, 0.002)
        longitude = OFFICE_LON + rng.uniform(-0.002, 0.002)
        result = await validate_geofence(
            db,
            organization_id=organization.id,
            office_id=office.id,
            latitude=latitude,
            longitude=longitude,
            gps_accuracy_meters=8.0,
            policy=policy,
            device_timestamp=now,
            server_timestamp=now,
        )
        return result.status

    statuses: dict[str, int] = {}
    for _ in range(WARMUP):
        status = await one_check()
        statuses[status] = statuses.get(status, 0) + 1
    samples_ms: list[float] = []
    for _ in range(GEOFENCE_ITERATIONS):
        started = time.perf_counter()
        status = await one_check()
        samples_ms.append((time.perf_counter() - started) * 1000.0)
        statuses[status] = statuses.get(status, 0) + 1
    return samples_ms, statuses


async def main() -> None:
    engine = create_async_engine(os.environ["DATABASE_URL"])
    calculation_summary, calculation_statuses = _benchmark_calculations()

    async with AsyncSession(engine) as db:
        version_row = (
            await db.execute(
                text("SELECT version() AS pg_version, postgis_full_version() AS postgis_version")
            )
        ).mappings().first()
        geofence_samples, geofence_statuses = await _geofence_samples(db)
        await db.rollback()  # discard all benchmark seed rows
    await engine.dispose()

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "logical_cpus": os.cpu_count(),
            "database": version_row["pg_version"],
            "postgis": version_row["postgis_version"],
        },
        "methodology": {
            "calculation": (
                f"{CALCULATION_ITERATIONS} deterministic fixed/rotating/flexible and overnight "
                f"employee-day calculations, {WARMUP} warmups; pure Python, no I/O"
            ),
            "geofence": (
                f"{GEOFENCE_ITERATIONS} sequential server-side validations against one office, "
                f"{WARMUP} warmups; each call executes PostGIS ST_DWithin and ST_Distance "
                "queries; seed rows are rolled back"
            ),
        },
        "results": {
            "attendance_calculation": {
                **calculation_summary,
                "status_distribution": calculation_statuses,
            },
            "postgis_geofence_validation": {
                **_summarize(geofence_samples),
                "status_distribution": geofence_statuses,
            },
        },
        "caveats": [
            "Latency and throughput only; this is not an accuracy, FAR, FRR, or PAD evaluation.",
            "No HTTP, JWT, biometric inference, Redis, or concurrent-user load is measured.",
            "Geofence results depend on the reported PostgreSQL/PostGIS host and connection path.",
            "Results are not a production capacity guarantee.",
        ],
    }
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    import asyncio

    asyncio.run(main())
