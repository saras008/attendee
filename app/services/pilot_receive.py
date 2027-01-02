"""Atomic transfer for explicitly authorized, private staging windows."""

import hashlib
import os
from datetime import timedelta
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.services.pilot_feed import MAX_BYTES, ClientWindow, read_feed
from app.services.pilot_sources import Observations


def receive(folder, org, namespace, stream, now, *, authorized=None):
    if folder.is_symlink() or not folder.is_dir() or folder.stat().st_mode & 0o077:
        raise ValueError("private directory required")
    plan = read_feed(folder / f"{org}.private.json", Observations)
    members = [p for p in plan.participants if p.namespace == namespace]
    if (
        plan.organization != org
        or len(members) != 1
        or not plan.start < plan.end
        or not now - timedelta(minutes=5) <= plan.end <= now
    ):
        raise ValueError("invalid plan")
    member = members[0]
    if authorized is not None and authorized != member:
        raise ValueError("participant mismatch")
    target = folder / f"{org}.{namespace}.client.json"
    payload = stream.read(MAX_BYTES + 1)
    if not payload or len(payload) > MAX_BYTES:
        raise ValueError("invalid size")
    # No replacement, including concurrent retries and unknown existing files.
    with NamedTemporaryFile(dir=folder) as draft:
        draft.write(payload)
        draft.flush()
        os.fsync(draft.fileno())
        window = read_feed(Path(draft.name), ClientWindow)
        if (window.organization, window.start, window.end) != (org, plan.start, plan.end) or len(
            window.cohorts
        ) != 1:
            raise ValueError("wrong window")
        cohort = window.cohorts[0]
        if (
            (cohort.site, cohort.build) != (member.site, member.build)
            or cohort.reported_at != plan.end
            or cohort.diagnostics is not None
            or any(
                item.transaction.version != 5
                or item.outcome == "pending"
                or not plan.start
                <= item.submitted
                <= (item.eligible_sync or item.submitted)
                <= plan.end
                for item in cohort.submissions
            )
        ):
            raise ValueError("invalid cohort")
        try:
            os.link(draft.name, target)
        except FileExistsError:
            read_feed(target, ClientWindow)
            with os.fdopen(
                os.open(target, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb"
            ) as old:
                if old.read(MAX_BYTES + 1) != payload:
                    raise ValueError("conflicting retry") from None
        directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    return hashlib.sha256(payload).hexdigest()
