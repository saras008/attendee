import asyncio
import logging

from fastapi import HTTPException, status
from redis.asyncio import Redis
from redis.asyncio.connection import BlockingConnectionPool, ConnectionPool
from redis.exceptions import RedisError

from app.core.cluster import redis_connect_args
from app.core.config import get_settings

logger = logging.getLogger("smart_attendance.rate_limit")

_POOL: ConnectionPool | None = None
_MAINTENANCE_POOL: ConnectionPool | None = None
_DASHBOARD_POOL: ConnectionPool | None = None


def _new_pool(size: int) -> BlockingConnectionPool:
    settings = get_settings()
    # Wait briefly for a released socket instead of immediately rejecting
    # request 21. Keep network timeouts and the existing fail-closed policy.
    return BlockingConnectionPool.from_url(
        settings.redis_url,
        max_connections=size,
        timeout=1,
        socket_connect_timeout=2,
        socket_timeout=2,
        decode_responses=False,
        **redis_connect_args(settings),
    )


def get_rate_limit_pool() -> ConnectionPool:
    global _POOL
    if _POOL is None:
        _POOL = _new_pool(20)
    return _POOL


def get_maintenance_pool() -> ConnectionPool:
    # A login burst must not consume the heartbeat publisher's last socket.
    global _MAINTENANCE_POOL
    if _MAINTENANCE_POOL is None:
        _MAINTENANCE_POOL = _new_pool(2)
    return _MAINTENANCE_POOL


def get_dashboard_pool() -> ConnectionPool:
    # Optional reads cannot consume the login or maintenance connection budget.
    global _DASHBOARD_POOL
    if _DASHBOARD_POOL is None:
        _DASHBOARD_POOL = _new_pool(4)
    return _DASHBOARD_POOL


async def close_rate_limit_pool() -> None:
    global _POOL, _MAINTENANCE_POOL, _DASHBOARD_POOL
    pools = (_POOL, _MAINTENANCE_POOL, _DASHBOARD_POOL)
    _POOL = _MAINTENANCE_POOL = _DASHBOARD_POOL = None
    await asyncio.gather(*(pool.disconnect() for pool in pools if pool is not None))


async def enforce_rate_limit(
    key: str,
    max_requests: int,
    window_seconds: int,
    *,
    fail_closed: bool = False,
) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return
    redis = Redis(connection_pool=get_rate_limit_pool())
    try:
        # Redis 7: avoid a permanent block if the client disconnects after INCR.
        async with redis.pipeline(transaction=True) as transaction:
            transaction.incr(key)
            transaction.expire(key, window_seconds, nx=True)
            count, _ = await transaction.execute()
        if count > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
            )
    except HTTPException:
        raise
    except (RedisError, OSError):
        logger.warning("Rate limit backend unavailable", extra={"fail_closed": fail_closed})
        if fail_closed:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiting service unavailable. Please try again later.",
            ) from None
        return
    finally:
        await redis.aclose()
