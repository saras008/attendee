"""Dedicated processes for urgent delivery, ordinary delivery and report rendering."""

import argparse
import asyncio
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import or_

from app.core.config import get_settings
from app.models.entities import PolicyNotice

INTERVAL = {"sos": 2, "notifications": 30, "reports": 5}
MAX_AGE = {"sos": 60, "notifications": 300, "reports": 1800}
log = logging.getLogger("smart_attendance.worker")


def urgent_notice():
    return or_(PolicyNotice.event.startswith("driver-sos:"), PolicyNotice.event.startswith("sos:"))


def state_file(lane):
    return Path(get_settings().cleanup_state_path).with_name(f"worker-{lane}.json")


def heartbeat(lane, ok):
    path = state_file(lane)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps({"timestamp": datetime.now(UTC).isoformat(), "ok": ok}))
    tmp.replace(path)


def healthy(lane):
    try:
        state = json.loads(state_file(lane).read_text())
        age = (datetime.now(UTC) - datetime.fromisoformat(state["timestamp"])).total_seconds()
        return state["ok"] is True and 0 <= age < MAX_AGE[lane]
    except (OSError, ValueError, TypeError, KeyError):
        return False


async def serve(lane):
    from app.attendance.services import policy_notices
    from app.core.maintenance import status

    if lane == "reports":
        from app.phase6 import report_files

    loop = asyncio.get_running_loop()
    next_expiry = 0
    previous = None
    while True:
        delay = INTERVAL[lane]
        try:
            window = status(get_settings())
            if window["state"] == "active" and (
                window["mode"] == "restore"
                or (lane == "reports" and (not window["modules"] or "reports" in window["modules"]))
            ):
                heartbeat(lane, True)
                await asyncio.sleep(delay)
                continue
            if lane == "reports":
                if await report_files.run_once():
                    delay = 0
                ok = True
            else:
                due = lane == "notifications" and loop.time() >= next_expiry
                ok = await policy_notices.run(check_expiry=due, urgent=lane == "sos")
                if lane == "notifications":
                    from app.jobs.operations_delivery import run_operations

                    ok = await run_operations() and ok
                    from app.core.database import AsyncSessionLocal
                    from app.guard.security_worker import escalate

                    async with AsyncSessionLocal.begin() as db:
                        await escalate(db)
                if due:
                    next_expiry = loop.time() + 3600
        except Exception:  # noqa: BLE001 - restart the poll without logging delivery secrets
            ok = False
        if previous != ok:
            log.log(
                logging.INFO if ok else logging.ERROR,
                "queue available" if ok else "queue degraded",
                extra={"extra_fields": {"lane": lane}},
            )
            previous = ok
        heartbeat(lane, ok)
        await asyncio.sleep(delay)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("lane", choices=INTERVAL)
    parser.add_argument("--health", action="store_true")
    args = parser.parse_args()
    if args.health:
        raise SystemExit(0 if healthy(args.lane) else 1)
    asyncio.run(serve(args.lane))
