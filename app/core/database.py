import os

from fastapi import HTTPException
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.cluster import request_connection
from app.core.config import get_settings
from app.core.pool_limits import ping_idle_ms, session_limits
from app.core.pool_ping import install_idle_ping

settings = get_settings()
_limits = session_limits(
    os.environ, cluster=bool(settings.cluster_node), process=settings.app_process
)
_http = settings.app_process == "api" or (
    settings.app_env == "test" and settings.app_process is None
)
_idle_ms = ping_idle_ms(os.environ) if _http and os.getenv("ISOLATED_QUEUE_PROCESS") != "1" else 0
_request_url, _request_args = request_connection(settings, os.environ)
engine = create_async_engine(
    _request_url,
    pool_pre_ping=not _idle_ms,
    connect_args=_request_args,
    **_limits,
)
if _idle_ms:
    install_idle_ping(engine.pool, engine.dialect, _idle_ms)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db():
    try:
        async with AsyncSessionLocal() as session:
            yield session
    except PoolTimeout:
        # Release the session before reporting saturation. Never retry writes here.
        raise HTTPException(
            status_code=503,
            detail="Database capacity temporarily unavailable",
            headers={"Retry-After": "1", "Cache-Control": "no-store"},
        ) from None


async def close_pools():
    from app.backups.receipts import close_receipt_pool

    try:
        await close_receipt_pool()
    finally:
        await engine.dispose()
