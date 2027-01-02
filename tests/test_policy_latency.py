"""Paired resolver measurements on one attested disposable PostGIS connection."""

import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from statistics import median
from time import perf_counter_ns

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance.services.policy import resolve_policy
from app.models.entities import AttendancePolicy, Office
from scripts.scale_mobile import p95_seconds
from tests.conftest import engine


async def baseline(db, *, organization_id, office_id, on_date, now):
    """The pre-wave-14 lookup for a non-null office with an active policy."""
    active = select(AttendancePolicy).where(
        AttendancePolicy.organization_id == organization_id,
        AttendancePolicy.status == "active",
        AttendancePolicy.effective_from <= on_date,
        AttendancePolicy.effective_until > on_date,
    )
    for office in (office_id, None):
        policy = await db.scalar(
            active.where(AttendancePolicy.office_id == office)
            .order_by(AttendancePolicy.effective_from.desc(), AttendancePolicy.created_at.desc())
            .limit(1)
        )
        if policy is not None:
            return policy
    raise AssertionError("Missing fixture policy")


def summarize(values):
    return {
        "median_ms": round(median(values) / 1_000_000, 4),
        "p95_ms": round(p95_seconds(values) / 1_000_000, 4),
    }


def test_paired_policy_lookup(seed):
    async def run():
        org = seed["org"].id
        day = date(2027, 1, 2)
        async with AsyncSession(engine) as db:
            sites = [
                Office(organization_id=org, name=name, code=name, latitude=0, longitude=0)
                for name in ("fallback", "office")
            ]
            db.add_all(sites)
            await db.flush()
            global_policy, local_policy = [
                AttendancePolicy(
                    organization_id=org,
                    office_id=office_id,
                    name=name,
                    code=name,
                    effective_from=day - timedelta(days=index),
                    effective_until=day + timedelta(days=7),
                )
                for index, (name, office_id) in enumerate((("global", None), ("site", sites[1].id)))
            ]
            db.add_all([global_policy, local_policy])
            await db.flush()
            connection = await db.connection()
            calls = 0

            @event.listens_for(connection.sync_connection, "before_cursor_execute")
            def count(*_):
                nonlocal calls
                calls += 1

            cases = [
                ("fallback", sites[0].id, global_policy),
                ("office", sites[1].id, local_policy),
            ]
            measurements = {name: {"before": [], "after": []} for name, _, _ in cases}
            functions = [("before", baseline), ("after", resolve_policy)]
            # Reverse AB/BA on every pair, alternate the first scope every two
            # pairs. Discard eight warm-ups for statement preparation and plans.
            for iteration in range(-8, 100):
                for scope, site, expected in cases if iteration % 4 < 2 else cases[::-1]:
                    args = {
                        "organization_id": org,
                        "office_id": site,
                        "on_date": day,
                        "now": datetime.now(UTC),
                    }
                    for label, fn in functions if iteration % 2 == 0 else functions[::-1]:
                        previous = calls
                        start = perf_counter_ns()
                        policy = await fn(db, **args)
                        elapsed = perf_counter_ns() - start
                        assert policy is expected
                        assert calls - previous == (
                            2 if label == "before" and scope == "fallback" else 1
                        )
                        if iteration >= 0:
                            measurements[scope][label].append(elapsed)
            report = {}
            for scope, samples in measurements.items():
                differences = [
                    b - a for a, b in zip(samples["before"], samples["after"], strict=True)
                ]
                report[scope] = {
                    "pairs": len(differences),
                    "before": summarize(samples["before"]),
                    "after": summarize(samples["after"]),
                    "median_paired_delta_ms": round(median(differences) / 1_000_000, 4),
                    "after_faster": sum(t < 0 for t in differences),
                }
            print(json.dumps({"paired_policy": report}), flush=True)

    asyncio.run(run())
