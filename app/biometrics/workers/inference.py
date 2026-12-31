import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from contextvars import copy_context
from functools import lru_cache, partial
from typing import Any, TypeVar

from app.core.config import get_settings

T = TypeVar("T")


class BoundedInferenceExecutor:
    """Keep CPU-bound model inference off the FastAPI event loop."""

    def __init__(self, concurrency: int = 4, *, isolated: bool = False):
        self._pool = (
            ThreadPoolExecutor(max_workers=max(1, concurrency), thread_name_prefix="face-inference")
            if isolated
            else None
        )
        self._semaphore = asyncio.Semaphore(max(1, concurrency))

    async def run(self, function: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        async with self._semaphore:
            if self._pool is None:
                return await asyncio.to_thread(function, *args, **kwargs)
            call = partial(copy_context().run, function, *args, **kwargs)
            return await asyncio.get_running_loop().run_in_executor(self._pool, call)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=True, cancel_futures=True)


@lru_cache
def get_inference_executor() -> BoundedInferenceExecutor:
    settings = get_settings()
    return BoundedInferenceExecutor(
        settings.biometric_inference_concurrency, isolated=settings.biometric_isolated_threads
    )
