import json
import unittest
from uuid import UUID

from app.services.pilot_metrics import Export, evaluate
from scripts.pilot_metrics import DEMO_ORG, drill, synthetic


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.data = synthetic()
        self.group = self.data["cohorts"][0]
        self.receipts = self.group["receipts"]
        self.events = self.group["submissions"]

    def report(self, org=DEMO_ORG):
        return evaluate(Export.model_validate_json(json.dumps(self.data)), organization=org)[
            "overall"
        ]

    def test_drill(self):
        result = drill()
        self.assertFalse(result["baseline"]["hold"])
        base = result["baseline"]["overall"]
        self.assertEqual(base["delivery"], {"count": 99, "total": 100, "percent": 99})
        self.assertEqual(base["crash_free"]["percent"], 99.5)
        self.assertEqual(base["coverage"]["total"], 201)
        self.assertEqual(base["home"]["p95_ms"], 3000)
        self.assertEqual(base["sync"]["p95_ms"], 60000)
        self.assertEqual((base["retries"], base["business_rejections"]), (10, 1))
        self.assertTrue(result["outage"]["hold"])
        self.assertEqual(result["outage"]["overall"]["stale_sources"], ["diagnostics"])
        self.assertTrue(result["sev1"]["hold"])
        self.assertTrue(result["sev1"]["overall"]["incidents"][0]["escalate"])
        self.assertEqual(result["sev1"]["overall"]["missing_evidence"], 1)

    def test_scope(self):
        with self.assertRaises(PermissionError):
            self.report(UUID(int=3))
        self.group["email"] = "invalid"
        with self.assertRaises(ValueError):
            self.report()

    def test_replay(self):
        self.receipts.append(self.receipts[0].copy())
        self.assertEqual(self.report()["duplicates"], 0)
        self.receipts[-1]["receipt"] = str(UUID(int=800))
        self.assertEqual(self.report()["duplicates"], 1)

    def test_assignment_collision(self):
        self.receipts[0]["assignment"] = self.receipts[1]["assignment"]
        self.assertEqual(self.report()["duplicates"], 1)
        self.receipts[0]["action"] = "out"
        self.assertEqual(self.report()["duplicates"], 0)

    def test_checkout_updates_same_attendance_record(self):
        first, second = self.receipts[:2]
        second.update(
            action="out",
            assignment=first["assignment"],
            server_record=first["server_record"],
            restored_record=first["server_record"],
        )
        self.assertEqual(self.report()["duplicates"], 0)
        second["assignment"] = self.receipts[2]["assignment"]
        self.assertEqual(self.report()["duplicates"], 1)
        second["action"] = "in"
        self.assertGreaterEqual(self.report()["duplicates"], 1)

    def test_technical(self):
        for n in range(2, 7):
            self.receipts.pop()
            self.events[100 - n]["outcome"] = "technical"
            result = self.report()
            self.assertEqual(result["technical_10m"]["percent"], n)
            self.assertEqual(bool(result["alerts"]), n > 5)

    def test_integrity(self):
        self.receipts[0]["restored_record"] = None
        self.group["unauthorized"] = 1
        self.assertEqual(
            {a["reason"] for a in self.report()["alerts"]}, {"tenant_access", "recovery_mismatch"}
        )

    def test_timeout(self):
        self.events[99].update(outcome="timeout", eligible_sync=self.data["end"])
        result = self.report()
        self.assertEqual(result["sync"]["timeouts"], 1)
        self.assertIn("sync_unconfirmed", result["reasons"])

    def test_sev2(self):
        self.group["incidents"] = [{"severity": "SEV-2", "detected": self.data["start"]}]
        self.assertIn("severe_incident", self.report()["reasons"])
        self.assertTrue(self.report()["incidents"][0]["escalate"])

    def test_empty(self):
        self.data["cohorts"] = []
        self.assertEqual(self.report()["status"], "hold")
        self.assertIsNone(self.report()["delivery"]["percent"])

    def test_site_does_not_hide_behind_average(self):
        other = synthetic()["cohorts"][0]
        other.update(
            site=str(UUID(int=999)), submissions=[], receipts=[], measured=0, crashed_sessions=0
        )
        self.data["cohorts"].append(other)
        result = evaluate(Export.model_validate_json(json.dumps(self.data)), organization=DEMO_ORG)
        self.assertTrue(result["hold"])
        self.assertEqual(result["by_build"][10]["coverage"]["total"], 402)
        self.assertEqual(result["by_site"][other["site"]]["status"], "hold")
        self.assertEqual(result["by_site"][self.group["site"]]["status"], "targets_met")

    def test_stale_and_warn(self):
        self.group["reported"]["critical"] = self.events[0]["submitted"]
        self.group.update(storage_percent=81, certificate_near_expiry=True, old_version=True)
        self.events[99]["submitted"] = self.data["start"]
        result = self.report()
        self.assertEqual(result["stale_sources"], ["critical"])
        self.assertEqual(
            {a["reason"] for a in result["alerts"]},
            {"storage", "certificate", "old_version", "queue_age"},
        )
