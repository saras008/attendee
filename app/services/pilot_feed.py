"""Join pre-authorized, pseudonymous feeds for a single organization's read-only dashboard."""

import json
import os
import stat
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, NonNegativeInt, PositiveInt

from app.services.pilot_metrics import Export, Record, Submission, evaluate

MAX_BYTES = 4 * 1024 * 1024


class Diagnostics(Record):
    reported_at: AwareDatetime
    sessions: NonNegativeInt
    measured: NonNegativeInt
    crashed_sessions: NonNegativeInt


class ClientCohort(Record):
    site: UUID
    build: PositiveInt
    reported_at: AwareDatetime
    submissions: list[Submission]
    diagnostics: Diagnostics | None = None


class ClientWindow(Record):
    # Never accept a queue-only rehearsal as a complete history of attempts.
    source: Literal["attempt_history"]
    organization: UUID
    start: AwareDatetime
    end: AwareDatetime
    cohorts: list[ClientCohort]


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate field")
        result[key] = value
    return result


def read_feed(path: Path, model):
    # Refuse links and special files. Never emit the source or validation details.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("regular file required")
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("oversize")
    json.loads(raw, object_pairs_hook=_unique)
    return model.model_validate_json(raw)


def assemble(
    server: Export, client: ClientWindow, org: UUID, scope: set[tuple[UUID, int]], now: datetime
):
    if (
        not scope
        or server.organization != org
        or client.organization != org
        or server.start != client.start
        or server.end != client.end
        or not now - timedelta(minutes=5) <= server.end <= now
        or {(g.site, g.build) for g in server.cohorts} != scope
    ):
        raise ValueError("window mismatch")
    incoming = {(g.site, g.build): g for g in client.cohorts}
    if incoming.keys() != scope or len(incoming) != len(client.cohorts):
        raise ValueError("cohort mismatch")
    data = server.model_dump()
    for row in data["cohorts"]:
        if (
            row["submissions"]
            or row["sessions"]
            or {"client", "diagnostics"} & row["reported"].keys()
        ):
            raise ValueError("ambiguous sources")
        sample = incoming[(row["site"], row["build"])]
        if any(
            entry.submitted > sample.reported_at
            or (
                entry.eligible_sync
                and not entry.submitted <= entry.eligible_sync <= sample.reported_at
            )
            for entry in sample.submissions
        ):
            raise ValueError("invalid observation time")
        row["reported"]["client"] = sample.reported_at
        row["submissions"] = sample.submissions
        if sample.diagnostics:
            row.update(sample.diagnostics.model_dump(exclude={"reported_at"}))
            row["reported"]["diagnostics"] = sample.diagnostics.reported_at
    # Revalidate cross-cohort ownership, chronology and counts after joining.
    return Export.model_validate(data)


def publish(source: Path, output: Path, org: UUID, scope: set[tuple[UUID, int]], now: datetime):
    if source.samefile(output):
        raise ValueError("separate directories required")
    merged = assemble(
        read_feed(source / f"{org}.server.json", Export),
        read_feed(source / f"{org}.client.json", ClientWindow),
        org,
        scope,
        now,
    )
    return publish_assembled(merged, output, org, now)


def publish_assembled(merged: Export, output: Path, org: UUID, now: datetime):
    import fcntl

    report = evaluate(merged, organization=org)
    raw = merged.model_dump_json().encode()
    if len(raw) > MAX_BYTES:
        raise ValueError("oversize")
    target = output / f"{org}.json"
    changed = True
    # Lock the directory, not the replaced inode. Crash-safe publication on local POSIX.
    folder = os.open(output, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        try:
            previous = read_feed(target, Export)
        except FileNotFoundError:
            previous = None
        if previous:
            if previous.organization != org or merged.end < previous.end:
                raise ValueError("out-of-order publication")
            if previous.end == merged.end:
                if previous != merged:
                    raise ValueError("conflicting publication")
                changed = False
        if changed:
            with NamedTemporaryFile(dir=output, delete_on_close=False) as temporary:
                temporary.write(raw)
                temporary.flush()
                os.fsync(temporary.fileno())
                temporary.close()
                Path(temporary.name).replace(target)
            os.fsync(folder)
    finally:
        os.close(folder)
    stale = set(report["overall"]["stale_sources"])
    for cohort in merged.cohorts:
        for key, reported_at in cohort.reported.items():
            if now - reported_at > timedelta(seconds=30 if key == "critical" else 300):
                stale.add(key)
    return {
        "changed": changed,
        "cohorts": len(merged.cohorts),
        "alerts": report["overall"]["alerts"],
        "stale_sources": sorted(stale),
        "metrics_hold": report["hold"] or bool(stale),
    }
