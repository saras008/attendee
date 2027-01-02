import asyncio
import json
import os
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch
from uuid import UUID

from app.services import mobile_health
from app.services.pilot_feed import MAX_BYTES, publish
from scripts.pilot_metrics import DEMO_ORG, synthetic


class PilotFeedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name)
        self.output = self.source / "reports"
        self.output.mkdir()
        self.destination = self.output / f"{DEMO_ORG}.json"
        self.enterContext(patch.dict(os.environ, MOBILE_PILOT_EXPORT_DIR=str(self.output)))
        self.server = synthetic()
        self.now = datetime.fromisoformat(self.server["end"])
        self.client = {**self.server, "source": "attempt_history", "cohorts": []}
        cohort = self.server["cohorts"].pop()
        self.scope = set()
        self.sites = {}
        for start, stop in [(0, 10), (10, 20)]:
            row = deepcopy(cohort)
            site = UUID(int=start + 2)
            self.sites[str(site)] = f"Office {start}"
            self.scope.add((site, row["build"]))
            row["site"] = str(site)
            observations = row["submissions"][start:stop]
            observations[-1]["outcome"] = "technical"
            row["receipts"] = row["receipts"][start : stop - 1]
            row.update(submissions=[], sessions=0, measured=0, crashed_sessions=0)
            self.server["cohorts"].append(row)
            self.client["cohorts"].append(
                {
                    "site": row["site"],
                    "build": row["build"],
                    "reported_at": row["reported"].pop("client"),
                    "submissions": observations,
                    "diagnostics": {
                        "reported_at": row["reported"].pop("diagnostics"),
                        "sessions": 201,
                        "measured": 200,
                        "crashed_sessions": 1,
                    },
                }
            )

    def publish(self):
        for kind, source in (("server", self.server), ("client", self.client)):
            (self.source / f"{DEMO_ORG}.{kind}.json").write_text(json.dumps(source))
        return publish(self.source, self.output, DEMO_ORG, self.scope, self.now)

    def incidents(self):
        db = AsyncMock()
        db.execute.side_effect = [[], [(UUID(k), v) for k, v in self.sites.items()]]
        return asyncio.run(mobile_health.incidents(db, DEMO_ORG, self.now))

    def test_cross_site_threshold_without_duplicate_or_wrong_scope(self):
        result = self.publish()
        self.assertEqual(
            result["alerts"], [{"priority": "critical", "reason": "technical_failures"}]
        )
        dashboard = self.incidents()
        self.assertTrue(dashboard["pilot_available"])
        self.assertEqual(len(dashboard["groups"]), 1)
        self.assertEqual(dashboard["groups"][0]["alerts"][0]["severity"], 1)
        self.sites.popitem()
        self.assertFalse(self.incidents()["pilot_available"])
        self.assertEqual(self.incidents()["groups"], [])

    def test_exactly_five_percent_and_retry_are_not_incidents(self):
        group = self.client["cohorts"][0]
        group["submissions"][-1]["outcome"] = "pending"
        group["submissions"].append(group["submissions"][0].copy())
        self.assertEqual(self.publish()["alerts"], [])
        self.assertEqual(self.incidents()["groups"], [])

    def test_replay_and_private_summary(self):
        result = self.publish()
        self.assertTrue(result["changed"])
        self.assertNotIn(str(DEMO_ORG), json.dumps(result))
        self.assertNotIn("transaction", json.dumps(result))
        self.assertEqual(self.destination.stat().st_mode & 0o777, 0o600)
        self.assertFalse(self.publish()["changed"])
        snapshot = mobile_health.pilot_snapshot(DEMO_ORG, self.now)
        self.assertEqual(snapshot["overall"]["coverage"]["count"], 400)
        self.assertIsNotNone(mobile_health.crash_sample(snapshot, self.sites, self.now))
        self.assertIsNone(mobile_health.pilot_snapshot(DEMO_ORG, self.now + timedelta(minutes=6)))

    def test_missing_diagnostics_does_not_hide_incidents(self):
        self.client["cohorts"][0].pop("diagnostics")
        result = self.publish()
        self.assertTrue(result["metrics_hold"])
        self.assertIn("diagnostics", result["stale_sources"])
        snapshot = mobile_health.pilot_snapshot(DEMO_ORG, self.now)
        self.assertIsNone(mobile_health.crash_sample(snapshot, self.sites, self.now))
        self.assertFalse(self.incidents()["pilot_available"])

    def test_mismatch_duplicate_ambiguous_and_malformed_block_before_writing(self):
        initial = deepcopy(self.client)
        for change in (
            {"organization": str(UUID(int=100))},
            {"source": "staging_snapshot"},
            {"end": self.server["start"]},
            {"cohorts": self.client["cohorts"][:1]},
            {"cohorts": self.client["cohorts"][:1] * 2},
            {"email": "invalid"},
        ):
            self.client = {**initial, **change}
            with self.assertRaises(ValueError):
                self.publish()
            self.assertFalse(self.destination.exists())
        self.client = initial
        self.client["cohorts"][0]["diagnostics"]["crashed_sessions"] = 300
        with self.assertRaises(ValueError):
            self.publish()
        self.client["cohorts"][0].pop("diagnostics")
        self.server["cohorts"][0]["reported"]["client"] = self.server["end"]
        with self.assertRaises(ValueError):
            self.publish()

    def test_previous_export_survives_conflict_corruption_and_disk_full(self):
        self.publish()
        original = self.destination.read_bytes()
        self.client["cohorts"][0]["diagnostics"]["sessions"] = 300
        with self.assertRaises(ValueError):
            self.publish()
        for doc in (b'{"foo":true,"foo":true}', b" " * (MAX_BYTES + 1)):
            (self.source / f"{DEMO_ORG}.server.json").write_bytes(doc)
            with self.assertRaises(ValueError):
                publish(self.source, self.output, DEMO_ORG, self.scope, self.now)
        self.now += timedelta(seconds=10)
        self.client["end"] = self.server["end"] = self.now.isoformat()
        with (
            patch("app.services.pilot_feed.os.fsync", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            self.publish()
        self.assertEqual(self.destination.read_bytes(), original)
        self.assertEqual(list(self.output.iterdir()), [self.destination])

    def test_does_not_repeat_local_failure_at_organization_level(self):
        self.server["cohorts"][1]["attendance_up"] = False
        self.publish()
        groups = self.incidents()["groups"]
        self.assertEqual(len(groups), 2)
        self.assertEqual(sum(len(group["alerts"]) for group in groups), 2)

    def test_future_rollback_and_stale_never_refresh_observation(self):
        self.now -= timedelta(seconds=1)
        with self.assertRaises(ValueError):
            self.publish()
        self.now += timedelta(seconds=1)
        self.publish()
        self.now += timedelta(seconds=31)
        current = self.publish()
        self.assertFalse(current["changed"])
        self.assertIn("critical", current["stale_sources"])
        self.assertFalse(self.incidents()["pilot_available"])
        previous = self.client["end"]
        self.client["end"] = self.server["end"] = self.now.isoformat()
        self.publish()
        self.client["end"] = self.server["end"] = previous
        with self.assertRaises(ValueError):
            self.publish()

    def test_panel_rejects_symbolic_link_and_duplicate_keys(self):
        self.publish()
        raw = self.destination.read_text()
        self.destination.write_text('{"cohorts":[],' + raw[1:])
        self.assertIsNone(mobile_health.pilot_snapshot(DEMO_ORG, self.now))
        self.destination.unlink()
        unrelated = self.source / "unrelated.json"
        unrelated.write_text(raw)
        self.destination.symlink_to(unrelated)
        self.assertIsNone(mobile_health.pilot_snapshot(DEMO_ORG, self.now))
        with self.assertRaises(OSError):
            self.publish()
