"""Mirror the primary's local maintenance files to the secondary via shared Redis."""

import asyncio
import hmac
import json
import logging
import time

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core import maintenance
from app.core.rate_limit import get_maintenance_pool

LOGGER = logging.getLogger("smart_attendance.cluster")
KEY = "attendance:maintenance:primary"
UNAVAILABLE = {
    "state": "active",
    "mode": "restore",
    "modules": [],
    "message": maintenance.ALTERNATIVE,
}


def signature(settings, payload):
    # Detect inconsistent signing keys, shared storage and public origin before
    # accepting traffic. Redis never receives any of these credentials.
    shared = json.dumps(
        [
            settings.cluster_release,
            settings.attendance_evidence_enabled,
            settings.selfie_retention_policy,
            settings.attendance_evidence_s3_access_key_id,
            settings.attendance_evidence_s3_secret_access_key,
            settings.device_web_bff_key,
            settings.web_mfa_origin,
            settings.storage_secret_key,
            settings.receipt_standby,
            settings.photo_export_key,
            settings.attendance_evidence_s3_bucket,
            settings.attendance_evidence_s3_prefix,
            settings.attendance_evidence_s3_region,
            settings.attendance_evidence_s3_endpoint_url,
        ]
    ).encode()
    return hmac.digest(settings.secret_key.encode(), shared + payload, "sha256")


async def publish(settings):
    failed = False
    while True:
        payload = json.dumps([time.time(), maintenance.status(settings)]).encode()
        try:
            async with Redis(connection_pool=get_maintenance_pool()) as cache:
                await cache.set(KEY, signature(settings, payload) + payload, ex=10)
            failed = False
        except (RedisError, OSError):
            if not failed:
                LOGGER.warning("Unable to publish maintenance state")
            failed = True
        await asyncio.sleep(2)


_pending: dict[asyncio.AbstractEventLoop, asyncio.Task] = {}


async def _read():
    try:
        async with Redis(connection_pool=get_maintenance_pool()) as cache:
            return await cache.get(KEY)
    except (RedisError, OSError):
        return None
    finally:
        _pending.pop(asyncio.get_running_loop(), None)


async def _heartbeat():
    # Share only an unfinished GET. Every caller checks the MAC and age.
    loop = asyncio.get_running_loop()
    task = _pending.get(loop)
    if task is None:
        task = loop.create_task(_read())
        _pending[loop] = task
    return await asyncio.shield(task)


async def current(settings):
    local = maintenance.status(settings)
    if settings.cluster_node != "secondary" or local.get("mode") == "restore":
        return local
    try:
        data = await _heartbeat()
        if data and hmac.compare_digest(data[:32], signature(settings, data[32:])):
            issued, window = json.loads(data[32:])
            if -2 <= time.time() - issued < 10:
                return window
    except (RedisError, OSError, ValueError):
        pass
    return UNAVAILABLE
