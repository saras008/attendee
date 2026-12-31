"""A batch acknowledgement must survive ORM expiration, never a failed commit."""

import unittest
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.attendance import api


class BatchSnapshotTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.batch = SimpleNamespace(
            id=uuid4(),
            batch_id="batch",
            employee_id=uuid4(),
            received_at=datetime.now(UTC),
            processing_status="completed",
            item_count=1,
            item_results=[
                {"client_event_id": "event", "status": "accepted", "_request_digest": "private"}
            ],
        )
        self.db = AsyncMock()
        self.fetch = self.enterContext(patch.object(api.sync_service, "results_for_batch"))
        self.enterContext(patch.object(api.sync_service, "sync_batch", return_value=self.batch))
        self.enterContext(patch.object(api, "_limit"))

    async def submit(self):
        return await api.submit_sync_batch(
            SimpleNamespace(state=SimpleNamespace(session_scope=(None, None, uuid4()))),
            SimpleNamespace(batch_id="batch"),
            object(),
            self.db,
            None,
        )

    async def test_snapshot_avoids_second_lookup_and_omits_internal_metadata(self):
        self.db.commit.side_effect = lambda: vars(self.batch).clear()
        response = await self.submit()
        self.db.commit.assert_awaited_once()
        self.fetch.assert_not_awaited()
        self.assertEqual(response.results[0].client_event_id, "event")
        self.assertNotIn("_request_digest", response.model_dump_json())

    async def test_commit_failure_propagates(self):
        self.db.commit.side_effect = RuntimeError("commit failed")
        with self.assertRaisesRegex(RuntimeError, "commit failed"):
            await self.submit()

    async def test_historical_batch_reconstructs_results(self):
        results = self.batch.item_results
        self.batch.item_results = None
        self.fetch.return_value = self.batch, results
        response = await self.submit()
        self.fetch.assert_awaited_once()
        self.assertEqual(response.results[0].status, "accepted")
        self.db.commit.assert_awaited_once()
