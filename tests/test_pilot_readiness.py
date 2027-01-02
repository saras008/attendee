import csv
import hashlib
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from itertools import cycle
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from scripts import mobile_uat, release_review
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
        self.endpoint = "https://staging.attendance.internal/api/v1"
        self.candidate = "staging:" + hashes["internal.apk"]
        (self.root / "verification.json").write_text(
            json.dumps(
                {
                    "environment": "staging",
                    "package": "com.smartattendance.employee.staging",
                    "version": "1.1.0",
                    "build": 42,
                    "sha256": hashes,
                    "mobile_revision": "b" * 40,
                    "device_proofs": True,
                    "api_base_url_sha256": hashlib.sha256(self.endpoint.encode()).hexdigest(),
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
        self.now = datetime(2025, 3, 1, 12, 10, tzinfo=UTC)
        self.operations = self.root / "ops.json"
        self.ci = self.root / "ci.json"
        self.ops = {
            "candidate": self.candidate,
            "organization": self.record["organization"],
            "api_revision": "a" * 40,
            "mobile_revision": "b" * 40,
            "deployment": {
                "https": True,
                "firewall": True,
                "secure_cookies": True,
                "internal_ports": True,
                "clock_sync": True,
                "admin_mfa": True,
                "secrets_reviewed": True,
                "monitoring": True,
                "ready": True,
                "evidence": self.record["evidence"]["deployment"],
            },
            "backup": {
                "full_at": (self.now - timedelta(hours=24)).isoformat(),
                "changes_at": (self.now - timedelta(minutes=15)).isoformat(),
                "off_host": True,
                "encrypted": True,
                "evidence_backed_up": True,
                "age_alerts": True,
                "retention": True,
                "evidence": self.record["evidence"]["26_off_host_backups"],
            },
            "restore": {
                "tested_at": "2025-02-15T12:00:00Z",
                "off_host": True,
                "pitr": True,
                "proofs": 1,
                "missing": 0,
                "duplicates": 0,
                "rpo_seconds": 900,
                "rto_seconds": 7200,
                "reconciled": True,
                "evidence": self.record["evidence"]["26_restore"],
            },
            "rollback": {
                "previous_api": "c" * 40,
                "previous_build": 41,
                "forward_schema": True,
                "pending_before": 2,
                "restored": 2,
                "missing": 0,
                "duplicates": 0,
                "old_client_ok": True,
                "new_client_ok": True,
                "evidence": self.record["evidence"]["37_rollback"],
            },
        }
        self.ci.write_text(
            json.dumps(
                release_review.receipt(
                    {job: {"result": "success"} for job in release_review.JOBS},
                    "a" * 40,
                    "b" * 40,
                    "refs/heads/main",
                )
            )
        )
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
        self.operations.write_text(json.dumps(self.ops))
        return evaluate(
            self.record,
            self.root,
            self.uat,
            endpoint=self.endpoint,
            operations=self.operations,
            ci=self.ci,
            revisions=("a" * 40, "b" * 40),
            now=self.now,
        )

    def test_operations_fail_closed(self):
        for group, field, value in [
            ("restore", "rpo_seconds", 900.1),
            ("restore", "rto_seconds", 7201),
            ("restore", "missing", 1),
            ("restore", "duplicates", 1),
            ("restore", "tested_at", "2024-10-01T12:00:00Z"),
            ("restore", "off_host", False),
            ("restore", "proofs", 0),
            ("backup", "encrypted", False),
            ("backup", "age_alerts", "yes"),
            ("backup", "changes_at", "2025-03-01T11:54:59Z"),
            ("backup", "full_at", "2025-02-28T12:09:59Z"),
            ("backup", "changes_at", "2025-03-01T12:10:01Z"),
            ("deployment", "https", False),
            ("deployment", "admin_mfa", False),
            ("deployment", "evidence", "EV-7777"),
            ("rollback", "previous_api", "a" * 40),
            ("rollback", "restored", 1),
            ("rollback", "pending_before", 0),
            ("rollback", "previous_build", 42),
            ("rollback", "old_client_ok", False),
            ("rollback", "missing", False),
        ]:
            with self.subTest(group=group, field=field):
                saved = self.ops[group][field]
                self.ops[group][field] = value
                report = self.check()
                self.assertEqual(report["decision"], "hold")
                self.assertIsNone(report["scope_sha256"])
                self.ops[group][field] = saved

    def test_backup_refresh_and_restore_order(self):
        self.ops["backup"]["changes_at"] = self.now.isoformat()
        self.assertEqual(self.check()["decision"], "approved")
        self.record["approvals"]["qa"]["at"] = "2025-02-01T00:00:00Z"
        self.assertIn("approvals.qa", self.check()["blockers"])

    def test_rollback_matches_manifest(self):
        path = self.root / "verification.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "previous_build": 40}))
        self.assertIn("operations.rollback", self.check()["blockers"])

    def test_ci_and_scope(self):
        self.ops["restore"]["proofs"] = 2
        self.assertIn("approvals.qa", self.check()["blockers"])
        self.ops["restore"]["proofs"] = 1
        self.ops["organization"] = str(uuid4())
        self.assertIsNone(self.check()["scope_sha256"])
        self.ops["organization"] = self.record["organization"]
        ci = json.loads(self.ci.read_text())
        ci["jobs"]["recovery"]["result"] = "failure"
        self.ci.write_text(json.dumps(ci))
        self.assertIn("ci_receipt", self.check()["blockers"])

    def test_untrusted_candidate(self):
        self.endpoint = "https://staging.example.test/api/v1"
        self.assertIn("staging_pair", self.check()["blockers"])

    def test_no_operations_even_with_approvals(self):
        report = evaluate(
            self.record,
            self.root,
            self.uat,
            endpoint=self.endpoint,
            ci=self.ci,
            revisions=("a" * 40, "b" * 40),
            now=self.now,
        )
        self.assertIn("operations", report["blockers"])
        self.assertIsNone(report["scope_sha256"])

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
        self.record["approvals"]["product"]["at"] = "2025-03-01T11:59:59Z"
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
