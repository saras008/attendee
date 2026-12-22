import logging

from fastapi import HTTPException, status
from redis.asyncio import Redis
from redis.asyncio.connection import ConnectionPool

from app.core.config import get_settings

logger = logging.getLogger("smart_attendance.rate_limit")

_POOL: ConnectionPool | None = None


def get_rate_limit_pool() -> ConnectionPool:
    global _POOL
    if _POOL is None:
        settings = get_settings()
        _POOL = ConnectionPool.from_url(
            settings.redis_url,
            max_connections=20,
            decode_responses=False,
        )
    return _POOL


async def close_rate_limit_pool() -> None:
    global _POOL
    if _POOL is not None:
        await _POOL.disconnect()
        _POOL = None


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
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, window_seconds)
        if count > max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
            )
    except HTTPException:
        raise
    except Exception:
        logger.warning("Rate limit backend unavailable", extra={"key": key, "fail_closed": fail_closed})
        if fail_closed:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Rate limiting service unavailable. Please try again later.",
            ) from None
        return
    finally:
        await redis.aclose()
