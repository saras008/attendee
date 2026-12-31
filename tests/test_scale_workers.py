import asyncio
import threading
import unittest
from contextvars import ContextVar

from app.biometrics.workers.inference import BoundedInferenceExecutor


class ScaleWorkers(unittest.IsolatedAsyncioTestCase):
    async def test_isolated_workers_preserve_context_and_do_not_starve_default_pool(self):
        worker = BoundedInferenceExecutor(1, isolated=True)
        tenant = ContextVar("tenant", default=None)
        tenant.set("synthetic")
        entered = threading.Event()
        resume = threading.Event()
        second = threading.Event()

        def blocked():
            entered.set()
            if not resume.wait(5):
                raise TimeoutError
            return tenant.get(), threading.current_thread().name

        try:
            first = asyncio.create_task(worker.run(blocked))
            self.assertTrue(await asyncio.to_thread(entered.wait, 2))
            queued = asyncio.create_task(worker.run(second.set))
            other = await asyncio.wait_for(asyncio.to_thread(threading.current_thread), 2)
            self.assertFalse(other.name.startswith("face-inference"))
            self.assertFalse(second.is_set())
            self.assertFalse(first.done())
            resume.set()
            value, name = await first
            self.assertEqual(value, "synthetic")
            self.assertTrue(name.startswith("face-inference"))
            await queued
            self.assertTrue(second.is_set())
        finally:
            resume.set()
            worker.close()

    async def test_validation_errors_propagate_and_release_capacity(self):
        for isolated in (True, False):
            worker = BoundedInferenceExecutor(1, isolated=isolated)
            try:
                with self.assertRaises(ValueError):
                    await worker.run(int, "invalid")
                self.assertEqual(await worker.run(pow, 2, exp=3), 8)
            finally:
                worker.close()
