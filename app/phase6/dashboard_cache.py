"""Short-lived aggregate rows only. Always resolve current rights and office scope first."""

import asyncio
import hashlib
import json
import time
from datetime import date, datetime
from typing import Literal

from pydantic import NonNegativeInt, TypeAdapter, ValidationError
from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.rate_limit import get_dashboard_pool
from app.permissions.context import HR_ADMIN, SUPER_ADMIN

_ROWS = TypeAdapter(list[tuple[date, Literal[1, 2, 3], NonNegativeInt, datetime | None]])
_IN_FLIGHT: dict[tuple[asyncio.AbstractEventLoop, str], asyncio.Future] = {}
_WAIT_SECONDS = 0.05


def daily_key(ctx, organization_id, office_id, site_ids, start, end, service_line):
    settings = get_settings()
    if not settings.dashboard_cache_ttl_seconds or not settings.redis_url:
        return None
    # These two single-role scopes are independent of employee/manager identity.
    # Mixed grants, personal reports, and team/office-limited roles always use SQL.
    if ctx.roles not in ({SUPER_ADMIN}, {HR_ADMIN}) or not site_ids:
        return None
    scope = (
        settings.app_env,
        settings.dashboard_cache_ttl_seconds,
        ctx.user.organization_id,
        ctx.organization_id,
        sorted(ctx.organization_ids),
        sorted(ctx.roles),
        organization_id,
        office_id,
        sorted(site_ids),
        start,
        end,
        service_line,
    )
    digest = hashlib.sha256(json.dumps(scope, default=str).encode()).hexdigest()
    return f"dashboard:daily:v1:{digest}"


async def daily_rows(key, load):
    if key is None:
        return await load()
    # Share work only between concurrent, independently authorized readers.
    # The initiating request owns its session. Never run its loader in a
    # detached task that can outlive the request.
    loop = asyncio.get_running_loop()
    scope = (loop, key)
    pending = _IN_FLIGHT.get(scope)
    if pending is not None:
        try:
            async with asyncio.timeout(_WAIT_SECONDS):
                rows = await asyncio.shield(pending)
        except TimeoutError:
            rows = None
        # A slow or cancelled leader must not block a follower's DB connection.
        return list(rows) if rows is not None else await load()

    pending = _IN_FLIGHT[scope] = loop.create_future()
    started = loop.time()
    try:
        rows = await _cached_rows(key, load)
        if loop.time() - started <= _WAIT_SECONDS:
            pending.set_result(tuple(rows))
        return rows
    finally:
        _IN_FLIGHT.pop(scope, None)
        if not pending.done():
            pending.set_result(None)


async def _cached_rows(key, load):
    try:
        async with asyncio.timeout(0.05), Redis(connection_pool=get_dashboard_pool()) as cache:
            raw = await cache.get(key)
            if raw is not None:
                return _ROWS.validate_json(raw, strict=True)
    except (RedisError, OSError, ValidationError):
        return await load()

    started = time.monotonic()
    rows = await load()
    # Do not extend the freshness window by the time spent executing SQL.
    remaining = get_settings().dashboard_cache_ttl_seconds * 1000 - int(
        (time.monotonic() - started) * 1000
    )
    if remaining > 50:
        try:
            async with asyncio.timeout(0.05), Redis(connection_pool=get_dashboard_pool()) as cache:
                await cache.set(key, _ROWS.dump_json(rows), px=remaining - 50, nx=True)
        except (RedisError, OSError):
            pass
    return rows
