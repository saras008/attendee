import csv
import hashlib
import json
import tempfile
import unittest
from itertools import cycle
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from scripts import mobile_uat
from scripts.pilot_readiness import evaluate, template


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        from scripts.pilot_readiness import verify_signer

        self.real_signer = verify_signer
        self.enterContext(patch("scripts.pilot_readiness.verify_signer"))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.uat = self.root / "uat.csv"
        hashes = {}
        for name in ("internal.apk", "upload.aab"):
            data = name.encode()
            (self.root / name).write_bytes(data)
            hashes[name] = hashlib.sha256(data).hexdigest()
        self.candidate = "staging:" + hashes["internal.apk"]
        (self.root / "verification.json").write_text(
            json.dumps(
                {
                    "environment": "staging",
                    "package": "com.smartattendance.employee.staging",
                    "version": "1.1.0",
                    "build": 42,
                    "sha256": hashes,
                }
            )
        )
        self.rows = mobile_uat.template(self.candidate)
        devices = cycle(sorted(mobile_uat.DEVICES))
        for i, row in enumerate(self.rows):
            row.update(
                device=next(devices),
                seconds="5",
                help="no",
                result="pass",
                blocker="no",
                evidence=f"EV-{i:04}",
            )
        self.save()
        self.record = template()
        self.record.update(
            organization=str(uuid4()),
            sites=["00000000-0000-0000-0000-000000000002"],
            owner="ops-1",
            max_participants=45,
            open_sev1=0,
            open_sev2=0,
        )
        for i, key in enumerate(self.record["evidence"]):
            self.record["evidence"][key] = f"EV-{1000 + i}"
        digest = self.check()["scope_sha256"]
        for i, key in enumerate(self.record["approvals"]):
            self.record["approvals"][key].update(
                decision="approved",
                reference=f"EV-{2000 + i}",
                at=f"2025-03-01T12:0{i}:00Z",
                scope_sha256=digest,
            )

    def save(self):
        with self.uat.open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=mobile_uat.FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)

    def check(self):
        return evaluate(self.record, self.root, self.uat)

    def test_complete(self):
        report = self.check()
        self.assertEqual(report["decision"], "approved", report)
        self.assertEqual(report["approval_ref"], "EV-2006")
        self.assertEqual(report["candidate"], self.candidate)
        self.assertEqual(report["build"], 42)

    def test_missing_one_proof(self):
        del self.record["evidence"]["29_liveness"]
        self.assertIn("evidence.29_liveness", self.check()["blockers"])
        self.assertIsNone(self.check()["approval_ref"])

    def test_synthetic_pair_no_pin(self):
        with patch("scripts.pilot_readiness.verify_signer", self.real_signer):
            self.assertIn("staging_pair", self.check()["blockers"])

    def test_invalid_approval(self):
        item = self.record["approvals"]["product"]
        item["reference"] = self.record["approvals"]["hr"]["reference"]
        self.assertIn("reused_approval", self.check()["blockers"])
        item["at"] = "2025-03-02"
        self.assertIn("approvals.product", self.check()["blockers"])

    def test_approvals(self):
        for role in self.record["approvals"]:
            with self.subTest(role=role):
                decision = self.record["approvals"][role]
                decision["decision"] = "hold"
                self.assertEqual(self.check()["decision"], "hold")
                decision["decision"] = "approved"
        self.record["approvals"]["product"]["at"] = "2024-01-01T00:00:00Z"
        self.assertIn("product_order", self.check()["blockers"])

    def test_reuse_on_new_scope(self):
        self.record["sites"] = [str(uuid4())]
        self.assertIn("approvals.qa", self.check()["blockers"])

    def test_no_default_and_no_empty_samples(self):
        self.assertEqual(evaluate(template(), None, None)["decision"], "hold")
        self.rows = []
        self.save()
        self.assertIn("uat", self.check()["blockers"])

    def test_critical_fail_or_changed_approval_material(self):
        self.rows[0]["result"] = "fail"
        self.save()
        self.assertIn("uat", self.check()["blockers"])
        self.rows[0].update(result="pass", seconds="12")
        self.save()
        self.assertIn("approvals.product", self.check()["blockers"])

    def test_artifact_mismatch(self):
        (self.root / "internal.apk").write_bytes(b"other")
        self.assertIn("staging_pair", self.check()["blockers"])

    def test_ineligible_scope(self):
        for key, value in [
            ("sites", []),
            ("sites", [self.record["sites"][0]] * 2),
            ("owner", ""),
            ("max_participants", 51),
            ("max_participants", False),
            ("open_sev1", 1),
            ("open_sev2", None),
        ]:
            with self.subTest(key=key):
                self.assertIn(
                    key, evaluate({**self.record, key: value}, self.root, self.uat)["blockers"]
                )
