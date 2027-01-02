"""Publish trusted site/build windows for the mobile health dashboard. No release decision."""

import argparse
import asyncio
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.services.pilot_feed import publish


def participant_windows(source, observations, org, scope):
    """Read one closed PilotVault window per authorized participant, never a partial set."""
    from app.services.pilot_feed import MAX_BYTES, ClientWindow, read_feed

    members = observations.participants
    if (
        observations.organization != org
        or not members
        or {(m.site, m.build) for m in members} != scope
        or len({m.namespace for m in members}) != len(members)
        or len({m.employee for m in members}) != len(members)
    ):
        raise ValueError("invalid participants")
    groups = {}
    owners = {}
    size = 0
    for member in members:
        window = read_feed(source / f"{org}.{member.namespace}.client.json", ClientWindow)
        size += len(window.model_dump_json().encode())
        if (
            size > MAX_BYTES
            or window.organization != org
            or window.start != observations.start
            or window.end != observations.end
            or len(window.cohorts) != 1
        ):
            raise ValueError("unexpected participant window")
        cohort = window.cohorts[0]
        key = member.site, member.build
        if (
            (cohort.site, cohort.build) != key
            or cohort.reported_at != window.end
            or cohort.diagnostics is not None
        ):
            raise ValueError("unexpected participant cohort")
        for item in cohort.submissions:
            if (
                item.transaction.version != 5
                or owners.setdefault(item.transaction, member.employee) != member.employee
            ):
                raise ValueError("ambiguous participant alias")
        if key in groups:
            groups[key].submissions.extend(cohort.submissions)
        else:
            groups[key] = cohort
    return ClientWindow(
        organization=org,
        start=observations.start,
        end=observations.end,
        source="attempt_history",
        cohorts=list(groups.values()),
    ), owners


async def from_database(source, output, org, scope, now, *, per_participant=False):
    from sqlalchemy import text

    from app.core.database import AsyncSessionLocal, engine, settings
    from app.services.pilot_feed import ClientWindow, publish_assembled, read_feed
    from app.services.pilot_metrics import Export
    from app.services.pilot_sources import Observations, collect

    if settings.app_env not in {"test", "staging"} or source.samefile(output):
        raise ValueError("isolated environment required")
    observations = read_feed(source / f"{org}.private.json", Observations)
    server = read_feed(source / f"{org}.server.json", Export)
    owners = None
    if per_participant:
        client, owners = participant_windows(source, observations, org, scope)
    else:
        client = read_feed(source / f"{org}.client.json", ClientWindow)
    try:
        async with AsyncSessionLocal() as db:
            await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
            merged = await collect(db, observations, server, client, org, scope, now, owners=owners)
    finally:
        await engine.dispose()
    return publish_assembled(merged, output, org, datetime.now(UTC))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", required=True, type=UUID)
    parser.add_argument("--cohort", action="append", required=True, metavar="SITE_UUID/BUILD")
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument(
        "--database", action="store_true", help="Read staging/test receipts from PostgreSQL"
    )
    parser.add_argument(
        "--participant-windows",
        action="store_true",
        help="Require each authorized staging participant's closed window, with --database",
    )
    args = parser.parse_args()
    if args.participant_windows and not args.database:
        parser.error("--participant-windows requires --database")
    try:
        scope = {(UUID(site), int(build)) for site, build in (v.split("/") for v in args.cohort)}
        if len(scope) != len(args.cohort) or any(build < 1 for _, build in scope):
            raise ValueError
    except ValueError:
        parser.error("Invalid or duplicate site/build.")
    failed = False
    previous = None
    while True:
        try:
            inputs = (args.source, args.output, args.organization, scope, datetime.now(UTC))
            result = (
                asyncio.run(from_database(*inputs, per_participant=args.participant_windows))
                if args.database
                else publish(*inputs)
            )
        except Exception as error:
            # Database errors can include private SQL parameters. Never print them.
            if not args.database and not isinstance(error, (OSError, ValueError, RecursionError)):
                raise
            if not failed:
                print('{"published":false,"check_sources":true}', flush=True)
            failed = True
        else:
            # One notification per state transition, including an unchanged
            # report aging out, and one recovery after an input failure.
            state = {k: v for k, v in result.items() if k != "changed"}
            if state != previous or failed:
                print(json.dumps(result), flush=True)
            previous = state
            failed = False
        if not args.watch:
            return 2 if failed else 0
        time.sleep(10)


if __name__ == "__main__":
    raise SystemExit(main())
