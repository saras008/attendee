"""Only synthetic in-memory queue transitions. No application settings or DB."""

import json
import unittest

from scripts.rollback_drill import advance_queue


class RollbackQueue(unittest.TestCase):
    def setUp(self):
        self.state = {"office_id": "synthetic", "events": []}
        advance_queue(self.state, "candidate")

    def test_delivery_across_both_switches(self):
        state = self.state
        for phase, profile in (("previous", "current"), ("restored candidate", "legacy")):
            pending = state["queued"]
            state = json.loads(json.dumps(state))
            self.assertEqual(advance_queue(state, phase), pending)
            self.assertEqual(pending["profile"], profile)
            self.assertEqual(state["events"].count(pending), 1)
        self.assertNotIn("queued", state)
        self.assertEqual(len({event["body"]["idempotency_key"] for event in state["events"]}), 6)

    def test_mismatch_halts_before_appending_or_consuming(self):
        for variant in ("lost", "content", "office", "version", "ack"):
            with self.subTest(variant=variant):
                state = json.loads(json.dumps(self.state))
                if variant == "lost":
                    del state["queued"]
                elif variant == "content":
                    state["queued"]["body"]["note"] = "changed"
                elif variant == "office":
                    state["office_id"] = "another"
                elif variant == "version":
                    state["queued"]["profile"] = "legacy"
                else:
                    state["queued"]["id"] = "unexpected"
                before = json.dumps(state)
                with self.assertRaises(RuntimeError):
                    advance_queue(state, "previous")
                self.assertEqual(json.dumps(state), before)
