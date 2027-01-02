"""A receipt is released only after a physical standby replayed the commit."""

import asyncio
import hashlib
import json
import os

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.cluster import database_connect_args
from app.core.config import get_settings
from app.core.pool_limits import api_limits


def fingerprint(kind, payload):
    data = [kind, payload.model_dump(mode="json", exclude_none=True)]
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()


def required(settings):
    return bool(settings.receipt_standby) or settings.app_env.strip().lower() in {
        "prod",
        "production",
    }


def protected(method, path, settings):
    if not required(settings):
        return False
    prefix = settings.api_v1_prefix.rstrip("/") + "/"
    if not path.startswith(prefix):
        return False
    route = path[len(prefix) :].strip("/")
    if method == "GET":
        return route.startswith("attendance/sync/batches/")
    return method == "POST" and (
        route
        in {
            "attendance/check-in",
            "attendance/check-out",
            "attendance/emergencies",
            "attendance/sync/batches",
            "guard/scans",
            "guard/sos",
            "driver/sos",
            "cleaning/photos",
            "cleaning/checklists",
            "cleaning/issues",
            "cleaning/material-notes",
            "cleaning/inspections",
            "photo-reviews",
        }
        or (route.startswith("driver/offline/") and route.endswith(("/sync", "/recover")))
    )


# A fixed insert position includes the commit record even with asynchronous commits.
# Never move the target while polling a busy primary.
REPLAY = """
SELECT count(*) = 1 AND bool_and(
  state = 'streaming' AND flush_lsn >= CAST(:target AS pg_lsn)
  AND replay_lsn >= CAST(:target AS pg_lsn)
  AND EXISTS (SELECT 1 FROM pg_replication_slots s
              WHERE s.active_pid = r.pid AND s.slot_type = 'physical' AND s.slot_name = :slot)
)
FROM pg_stat_replication r WHERE application_name = :slot
"""


async def wait_replay(conn, slot):
    statement = REPLAY
    if await conn.scalar(text("SELECT current_user='attendance_api'")):
        statement = "SELECT attendance_control.replayed(:slot, CAST(:target AS pg_lsn))"
    target = await conn.scalar(text("SELECT pg_current_wal_insert_lsn()"))
    while True:
        await conn.execute(text("SELECT pg_stat_clear_snapshot()"))
        if await conn.scalar(text(statement), {"target": target, "slot": slot}):
            return
        await asyncio.sleep(0.05)


# Do not compete with request sessions still checked out during response handling.
_pool = None


async def close_receipt_pool():
    global _pool
    pool, _pool = _pool, None
    if pool is not None:
        await pool.dispose()


async def confirmed(settings):
    global _pool
    if not settings.receipt_standby.strip():
        return False
    try:
        async with asyncio.timeout(5):
            if _pool is None:
                config = get_settings()
                _, limits = api_limits(os.environ, cluster=bool(config.cluster_node))
                _pool = create_async_engine(
                    config.database_url,
                    pool_pre_ping=True,
                    connect_args=database_connect_args(config),
                    **limits,
                )
            async with _pool.connect() as conn:
                await wait_replay(conn, settings.receipt_standby)
        return True
    except Exception:  # noqa: BLE001 - no infrastructure failure may release a receipt
        # The write may already be committed. Never suggest a fresh transaction ID.
        return False
