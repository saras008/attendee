"""Bounded HTTPS reads via the staging web BFF. Never log cookies or bodies."""

import argparse
import asyncio
import json
import math
import os
import re
import stat
import time
from collections import Counter
from pathlib import Path

import httpx

from scripts.check_native_postgres import compare

PATHS = {
    "history": "/attendance/records/me",
    "dashboard": "/admin/dashboard/summary?days=7",
    "portal": "/client-portal/overview",
}
MIX = ("history",) * 7 + ("dashboard",) * 2 + ("portal",)


def sessions(path, origin):
    if not re.fullmatch(r"https://[a-zA-Z0-9.-]+(?::[0-9]{1,5})?", origin):
        raise ValueError
    with path.open("r") as f:
        mode = os.fstat(f.fileno())
        if not stat.S_ISREG(mode.st_mode) or mode.st_mode & 0o077 or mode.st_uid != os.getuid():
            raise ValueError
        data = json.load(f)
    if (
        data["origin"] != origin
        or data["environment"] != "staging"
        or data["synthetic"] is not True
    ):
        raise ValueError
    tokens = data["sessions"]
    if set(tokens) != set(PATHS):
        raise ValueError
    for kind, group in tokens.items():
        if not isinstance(group, list) or len(group) != MIX.count(kind) * 100:
            raise ValueError
        if not all(
            isinstance(t, str) and re.fullmatch(r"[A-Za-z0-9._-]{20,8192}", t) for t in group
        ):
            raise ValueError
    if len({t for group in tokens.values() for t in group}) != 1000:
        raise ValueError
    sources = {k: iter(v) for k, v in tokens.items()}
    return [(kind, next(sources[kind])) for kind in MIX * 100]


def valid(kind, body):
    if not isinstance(body, dict):
        return False
    if kind == "history":
        return (
            isinstance(body.get("items"), list)
            and body.get("total") == 7
            and len(body["items"]) == 7
        )
    if kind == "dashboard":
        return isinstance(body.get("sites"), list) and isinstance(body.get("generated_at"), str)
    return isinstance(body.get("summary"), dict) and isinstance(body.get("sites"), list)


async def wave(client, origin, jobs):
    requests = [
        (
            kind,
            httpx.Request(
                "GET",
                origin + "/api/backend" + PATHS[kind],
                headers={"Cookie": "sa_access=" + token, "Accept": "application/json"},
            ),
        )
        for kind, token in jobs
    ]
    start = time.monotonic()

    async def read(kind, request):
        entered = time.monotonic()
        try:
            async with asyncio.timeout(30):
                response = await client.send(request, follow_redirects=False)
                status = response.status_code
                if status == 200 and not valid(kind, response.json()):
                    status = -1
        except (httpx.HTTPError, TimeoutError, ValueError):
            status = 0
        return kind, status, entered, time.monotonic()

    results = await asyncio.gather(*(read(*item) for item in requests))
    overlap = max(r[2] for r in results) <= min(r[3] for r in results)
    success = overlap
    metrics = {}
    for key in PATHS:
        rows = [r for r in results if r[0] == key]
        elapsed = sorted((r[3] - start) * 1000 for r in rows if r[1] == 200)
        p95 = elapsed[math.ceil(len(elapsed) * 0.95) - 1] if elapsed else None
        success = success and len(elapsed) == len(rows) and p95 is not None and p95 <= 1000
        metrics[key] = {"p95_ms": p95, "statuses": dict(Counter(r[1] for r in rows))}
    return {
        "requests": len(jobs),
        "routes": metrics,
        "client_overlap": overlap,
        "client_pass": success,
    }


async def run(args):
    compare(*(json.loads(p.read_text()) for p in args.reports))
    jobs = sessions(args.sessions, args.staging_origin)
    limits = httpx.Limits(max_connections=1000, max_keepalive_connections=1000)
    async with httpx.AsyncClient(limits=limits, trust_env=False, timeout=30) as client:
        passed = True
        for cycle in (1, 2):
            for n in (100, 250, 500, 750, 1000):
                report = await wave(client, args.staging_origin, jobs[:n])
                print(json.dumps({"round": cycle, **report}), flush=True)
                passed &= report["client_pass"]
                if any(set(r["statuses"]) != {200} for r in report["routes"].values()):
                    return False
        return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", nargs=2, type=Path, required=True)
    parser.add_argument("--sessions", required=True, type=Path)
    parser.add_argument("--staging-origin", required=True)
    parser.add_argument("--confirm-isolated-staging", action="store_true", required=True)
    try:
        ok = asyncio.run(run(parser.parse_args()))
    except (OSError, TypeError, KeyError, ValueError, httpx.HTTPError):
        raise SystemExit("Staging inputs or connection invalid. No session data logged.") from None
    raise SystemExit(0 if ok else 3)
