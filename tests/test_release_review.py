import csv
import hashlib
import tempfile
import unittest
from itertools import cycle
from pathlib import Path

from scripts.mobile_uat import DEVICES, FIELDS, template
from scripts.release_review import JOBS, receipt, review


class ReleaseReviewTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.folder = Path(work.name)
        self.jobs = {key: {"result": "success"} for key in JOBS}
        self.ci = receipt(self.jobs, "a" * 40, "b" * 40, "refs/heads/main")
        self.pair = {
            "environment": "staging",
            "package": "com.smartattendance.employee.staging",
            "mobile_revision": "b" * 40,
            "certificate_sha256": "c" * 64,
            "build": 11,
            "version": "1.0.0",
            "sha256": {},
        }
        for name in ("internal.apk", "upload.aab"):
            data = name.encode()
            (self.folder / name).write_bytes(data)
            self.pair["sha256"][name] = hashlib.sha256(data).hexdigest()
        self.rows = template("staging:" + self.pair["sha256"]["internal.apk"])
        devices = cycle(sorted(DEVICES))
        for index, row in enumerate(self.rows):
            row.update(
                result="pass",
                help="no",
                blocker="no",
                seconds="12",
                device=next(devices),
                evidence=f"EV-{index:04}",
            )

    def check(self):
        with (self.folder / "uat.csv").open("w", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(self.rows)
        return review(
            self.ci, self.pair, self.folder, self.folder / "uat.csv", "c" * 64, "a" * 40, "b" * 40
        )

    def test_any_failure_or_missing_job_blocks(self):
        for key in JOBS:
            for state in ("failure", "skipped", "cancelled", ""):
                with self.subTest(key=key, state=state), self.assertRaises(ValueError):
                    receipt(
                        {**self.jobs, key: {"result": state}}, "a" * 40, "b" * 40, "refs/heads/main"
                    )
        with self.assertRaises(ValueError):
            receipt({}, "a" * 40, "b" * 40, "refs/heads/main")

    def test_receipt_without_staging_is_obsolete(self):
        jobs = {name: result for name, result in self.jobs.items() if name != "staging"}
        with self.assertRaises(ValueError):
            receipt(jobs, "a" * 40, "b" * 40, "refs/heads/main")

    def test_branch_and_revision_mismatch(self):
        with self.assertRaises(ValueError):
            receipt(self.jobs, "a" * 40, "b" * 40, "refs/heads/test")
        for field in ("api", "mobile"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                old = self.ci[field]
                self.ci[field] = "d" * 40
                try:
                    self.check()
                finally:
                    self.ci[field] = old

    def test_approval_is_separate(self):
        result = self.check()
        self.assertEqual(result["decision"], "manual_review_only")
        self.assertEqual(len(result["evidence_sha256"]), 64)

    def test_tampering(self):
        for field, bad in [
            ("environment", "production"),
            ("mobile_revision", None),
            ("certificate_sha256", "d" * 64),
        ]:
            old = self.pair[field]
            self.pair[field] = bad
            with self.assertRaises(ValueError):
                self.check()
            self.pair[field] = old
        (self.folder / "upload.aab").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.check()

    def test_uat_blocker_and_other_build(self):
        self.rows[0]["blocker"] = "yes"
        with self.assertRaises(ValueError):
            self.check()
        self.rows[0].update(blocker="no", candidate="staging:" + "a" * 64)
        with self.assertRaises(ValueError):
            self.check()


class BranchFailureTests(unittest.TestCase):
    def test_failed_branch_never_emits_receipt(self):
        import json
        import os
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as tmp:

            def git(*args):
                subprocess.run(["git", *args], cwd=tmp, check=True, capture_output=True)

            git("init", "-b", "test-release")
            git("update-index", "--add", "--cacheinfo", "160000", "b" * 40, "mobile")
            git(
                "-c",
                "user.name=Local QA",
                "-c",
                "user.email=qa@example.test",
                "commit",
                "-m",
                "Synthetic candidate",
            )
            jobs = {job: {"result": "success"} for job in JOBS}
            env = {"PATH": os.environ["PATH"], "HOME": tmp, "PYTHONPATH": str(Path.cwd())}
            for branch, status, passed in [
                ("test-release", "failure", False),
                ("test-release", "success", False),
                ("main", "failure", False),
                ("main", "success", True),
            ]:
                jobs["security"]["result"] = status
                env.update(GITHUB_REF=f"refs/heads/{branch}", JOB_RESULTS=json.dumps(jobs))
                result = subprocess.run(
                    [sys.executable, "-m", "scripts.release_review", "--ci"],
                    cwd=tmp,
                    env=env,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode == 0, passed)
                self.assertEqual(bool(result.stdout), passed)
