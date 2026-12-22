import asyncio
from collections.abc import Callable
from functools import lru_cache
from typing import Any, TypeVar

from app.core.config import get_settings

T = TypeVar("T")


class BoundedInferenceExecutor:
    """Keep CPU-bound model inference off the FastAPI event loop."""

    def __init__(self, concurrency: int = 4):
        self._semaphore = asyncio.Semaphore(max(1, concurrency))

    async def run(self, function: Callable[..., T], *args: Any, **kwargs: Any) -> T:
        async with self._semaphore:
            return await asyncio.to_thread(function, *args, **kwargs)


@lru_cache
def get_inference_executor() -> BoundedInferenceExecutor:
    return BoundedInferenceExecutor(get_settings().biometric_inference_concurrency)
