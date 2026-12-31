"""Internal one-minute probes. Independent alert files need an off-host forwarder."""

import asyncio
import json
import math
import os
import shutil
import socket
import ssl
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from redis.asyncio import Redis
from sqlalchemy import select, text

from app.core.config import get_settings
from app.core.database import AsyncSessionLocal
from app.core.rate_limit import get_rate_limit_pool
from app.core.service_history import THRESHOLDS, backup_verified, record
from app.jobs.priority_worker import healthy, urgent_notice
from app.models.entities import PolicyNotice
from app.services.storage_profile_service import build_s3_client, get_active_target


async def _api():
    url = os.environ["MONITOR_API"].rstrip("/")
    async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
        response = await client.get(url + "/health/ready")
        return response.status_code == 200 and response.json().get("status") == "ready"


async def _writable():
    url = os.environ["MONITOR_API"].rstrip("/")
    async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
        response = await client.get(url + "/health/maintenance")
        response.raise_for_status()
        return response.json()["state"] in ("normal", "scheduled")


async def _database():
    async with AsyncSessionLocal() as db:
        return await db.scalar(text("SELECT 1")) == 1


async def _postgis():
    async with AsyncSessionLocal() as db:
        return bool(await db.scalar(text("SELECT postgis_version()")))


async def _redis():
    async with Redis(connection_pool=get_rate_limit_pool()) as redis:
        return await redis.ping()


async def _storage():
    async with AsyncSessionLocal() as db:
        target = await get_active_target(db)
    if target.backend == "local":
        # A local directory cannot attest to availability of private object storage.
        return None
    client = await asyncio.to_thread(build_s3_client, target)
    await asyncio.to_thread(client.head_bucket, Bucket=target.bucket)
    return True


async def _sos():
    if not healthy("sos"):
        return False
    async with AsyncSessionLocal() as db:
        overdue = await db.scalar(
            select(PolicyNotice.id)
            .where(
                urgent_notice(),
                PolicyNotice.push_pending,
                PolicyNotice.created_at < datetime.now(UTC) - timedelta(seconds=60),
            )
            .limit(1)
        )
        return overdue is None


def _backup():
    try:
        state = json.loads(Path(get_settings().backup_state_path).read_text())
        age = datetime.now(UTC) - datetime.fromisoformat(state["checked_at"])
        return (
            state["status"] == "ok"
            and timedelta() <= age <= timedelta(hours=26)
            and backup_verified(state, get_settings().app_env)
        )
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _tls():
    host = os.getenv("MONITOR_TLS_HOST")
    if not host:
        return None
    with (
        socket.create_connection((host, 443), timeout=3) as conn,
        ssl.create_default_context().wrap_socket(conn, server_hostname=host) as tls,
    ):
        return (ssl.cert_time_to_seconds(tls.getpeercert()["notAfter"]) - time.time()) / 86400


def _cpu():
    raw = Path("/proc/stat").read_text().splitlines()[0].split()[1:9]
    values = list(map(int, raw))
    return sum(values), values[3] + values[4]


async def _load():
    total, idle = _cpu()
    await asyncio.sleep(1)
    after, free = _cpu()
    return 100 * (1 - (free - idle) / (after - total))


def _memory():
    info = {
        key: int(value.split()[0])
        for key, value in (
            line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines()
        )
    }
    return 100 * (1 - info["MemAvailable"] / info["MemTotal"])


async def _bounded(check, failed=False):
    try:
        async with asyncio.timeout(7):
            return await check()
    except Exception:  # noqa: BLE001 - external probes must not log connection details
        return failed


async def probe(directory):
    checks = {
        "api": _api,
        "writable": _writable,
        "database": _database,
        "geofence": _postgis,
        "redis": _redis,
        "sos": _sos,
        "storage": _storage,
    }
    results = await asyncio.gather(
        *(_bounded(check) for check in checks.values()),
        _bounded(_load, None),
        _bounded(lambda: asyncio.to_thread(_memory), None),
        _bounded(lambda: asyncio.to_thread(_tls), -1),
    )
    disk = shutil.disk_usage(directory)
    return {
        **dict(zip(checks, results[: len(checks)], strict=True)),
        "cpu": results[-3],
        "memory": results[-2],
        "tls": results[-1],
        "disk": 100 * disk.used / disk.total,
        "reports": healthy("reports"),
        "notifications": healthy("notifications"),
        "backup": _backup(),
    }


async def main():
    directory = Path(get_settings().cleanup_state_path).parent
    directory.mkdir(parents=True, exist_ok=True)
    alerts = Path(os.environ["MONITOR_ALERT_DIR"])
    stage = os.getenv("MONITOR_STAGE", "pilot")
    limits = {
        key: float(os.getenv("MONITOR_" + key.upper(), default))
        for key, default in THRESHOLDS.items()
    }
    if (
        not all(math.isfinite(value) and value > 0 for value in limits.values())
        or limits["disk"] >= limits["disk_critical"]
    ):
        raise ValueError("Invalid monitor thresholds")
    while True:
        minute = int(time.time() // 60)
        try:
            record(directory, alerts, minute, stage, await probe(directory), limits)
        except Exception:  # noqa: BLE001 - keep probing after a failed cycle
            print('{"level":"critical","signal":"monitor"}', file=sys.stderr, flush=True)
        await asyncio.sleep(max(1, (minute + 1) * 60 + 10 - time.time()))


if __name__ == "__main__":
    asyncio.run(main())
