import os

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.cluster import database_connect_args
from app.core.config import get_settings

settings = get_settings()
# Queue processes do one unit at a time and cannot borrow the API pool.
_limits = {"pool_size": 1, "max_overflow": 0} if os.getenv("ISOLATED_QUEUE_PROCESS") == "1" else {}
engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args=database_connect_args(settings),
    **_limits,
)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db():
    async with AsyncSessionLocal() as session:
        yield session
