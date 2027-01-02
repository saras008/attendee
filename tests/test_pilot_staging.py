import json
import unittest
from uuid import UUID

from app.services.pilot_metrics import Export
from scripts.pilot_metrics import DEMO_ORG, synthetic
from scripts.pilot_staging import StagingSample, compare


class StagingTests(unittest.TestCase):
    def setUp(self):
        self.data = synthetic()
        group = self.data["cohorts"][0]
        group["receipts"] = group["receipts"][:1]
        self.sample = {
            "organization": self.data["organization"],
            "site": group["site"],
            "build": group["build"],
            "start": self.data["start"],
            "end": self.data["end"],
            "client_at": group["reported"].pop("client"),
            "diagnostics_at": group["reported"].pop("diagnostics"),
            "diagnostics": {"sessions": 3, "measured": 2, "crashed_sessions": 0},
            "submissions": [
                {
                    "transaction": "00000000-0000-0000-0000-000000000064",
                    "outcome": "sent",
                    "submitted": "2026-12-31T11:59:00.000Z",
                    "eligible_sync": "2026-12-31T11:59:00.000Z",
                }
            ],
        }
        group.update(sessions=0, measured=0, crashed_sessions=0, submissions=[])
        self.server = Export.model_validate_json(json.dumps(self.data))

    def run_sample(self):
        return compare(
            self.server, StagingSample.model_validate_json(json.dumps(self.sample)), DEMO_ORG
        )

    def test_staging_cannot_approve(self):
        result = self.run_sample()
        self.assertTrue(result["hold"])
        self.assertNotIn("transaction", json.dumps(result))
        self.assertEqual(result["measurements"]["sync"]["p95_ms"], 60000)
        self.assertEqual(result["measurements"]["coverage"]["count"], 2)
        self.assertIsNone(result["measurements"]["retries"])
        self.assertEqual(self.server.cohorts[0].sessions, 0)

    def test_untrusted_fields_and_bad_counts(self):
        for change in ({"email": "invalid"}, {"crashed_sessions": 3}):
            self.sample["diagnostics"] = {
                "sessions": 3,
                "measured": 2,
                "crashed_sessions": 0,
                **change,
            }
            with self.assertRaises(ValueError):
                self.run_sample()

    def test_wrong_scope(self):
        for key, value in (
            ("organization", str(UUID(int=4))),
            ("site", str(UUID(int=4))),
            ("build", 11),
            ("start", self.sample["end"]),
            ("client_at", self.sample["start"]),
        ):
            original = self.sample[key]
            self.sample[key] = value
            with self.assertRaises(ValueError):
                self.run_sample()
            self.sample[key] = original

    def test_no_overwriting_or_repeated_snapshot(self):
        self.server.cohorts[0].reported["client"] = self.server.end
        with self.assertRaises(ValueError):
            self.run_sample()
        self.server.cohorts[0].reported.pop("client")
        self.sample["submissions"] *= 2
        with self.assertRaises(ValueError):
            self.run_sample()

    def test_diagnostic_outage_and_receipt_missing(self):
        self.sample["diagnostics_at"] = self.sample["start"]
        self.server.cohorts[0].receipts.clear()
        metrics = self.run_sample()["measurements"]
        self.assertIn("diagnostics", metrics["stale_sources"])
        self.assertIn("missing_receipt", metrics["reasons"])
