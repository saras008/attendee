"""Coordinate periodic jobs across Uvicorn processes sharing one local state volume."""

import asyncio
import fcntl
import logging
import os
from collections.abc import Awaitable, Callable, Mapping
from contextlib import asynccontextmanager, nullcontext, suppress
from pathlib import Path

logger = logging.getLogger("smart_attendance.periodic")
Job = Callable[[], Awaitable[None]]


def _claim(fd: int) -> bool:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return False
    return True


async def _supervise(name: str, job: Job):
    # A stopped publisher would also leave the secondary unavailable.
    while True:
        try:
            await job()
        except Exception:  # noqa: BLE001 - do not expose database or provider credentials
            logger.error("Periodic job %s failed, retrying", name)
        else:
            logger.error("Periodic job %s returned unexpectedly, retrying", name)
        await asyncio.sleep(2)


async def _run(jobs: Mapping[str, Job], waiting_fd: int | None):
    if waiting_fd is not None:
        while not _claim(waiting_fd):
            await asyncio.sleep(1)
    async with asyncio.TaskGroup() as tasks:
        for name, job in jobs.items():
            tasks.create_task(_supervise(name, job), name=name)


@asynccontextmanager
async def periodic_jobs(jobs: Mapping[str, Job], lock_path: Path | None):
    """Only the lock holder starts jobs. A process exit also releases the lock."""
    # Open and check locking before startup completes. Never silently run without
    # exclusion on an unsupported or unwritable primary state volume.
    lock = (
        os.fdopen(os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600), "r+")
        if lock_path is not None
        else nullcontext()
    )
    # Keep the inode in place across restarts and the descriptor open until all
    # child cancellations complete, including asynchronous database cleanup.
    with lock as stream:
        waiting_fd = stream.fileno() if stream and not _claim(stream.fileno()) else None
        runner = asyncio.create_task(_run(jobs, waiting_fd))
        try:
            yield
        finally:
            runner.cancel()
            with suppress(asyncio.CancelledError):
                await runner
