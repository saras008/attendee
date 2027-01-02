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


class ReceiptCommandTests(unittest.TestCase):
    def test_ci_command(self):
        import json
        import os
        import subprocess
        import sys

        with tempfile.TemporaryDirectory() as folder:
            env = {
                "PATH": os.environ["PATH"],
                "HOME": folder,
                "GIT_CONFIG_NOSYSTEM": "1",
                "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            }

            def git(*args):
                return subprocess.check_output(
                    ["git", *args], cwd=folder, env=env, text=True
                ).strip()

            git("init", "--quiet")
            git("update-index", "--add", "--cacheinfo", "160000," + "b" * 40 + ",mobile")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.test",
                "commit",
                "-qm",
                "fixture",
            )
            api = git("rev-parse", "HEAD")
            results = json.dumps({job: {"result": "success"} for job in sorted(JOBS)})
            env.update(
                GITHUB_SHA=api,
                GITHUB_REF="refs/heads/main",
                GITHUB_EVENT_NAME="push",
                JOB_RESULTS=results,
            )

            def invoke(**updates):
                return subprocess.run(
                    [sys.executable, "-m", "scripts.release_review", "--ci"],
                    cwd=folder,
                    env=env | updates,
                    check=False,
                    text=True,
                    capture_output=True,
                )

            for event in ("push", "workflow_dispatch"):
                result = invoke(GITHUB_EVENT_NAME=event)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(
                    json.loads(result.stdout),
                    receipt(json.loads(results), api, "b" * 40, env["GITHUB_REF"]),
                )
            for invalid in (
                {"GITHUB_REF": "refs/heads/test-release"},
                {"JOB_RESULTS": results.replace("success", "failure", 1)},
                {"GITHUB_EVENT_NAME": "pull_request"},
                {"GITHUB_SHA": "c" * 40},
                {"JOB_RESULTS": results.replace('"result":', '"result":"failure","result":', 1)},
                {"JOB_RESULTS": results.replace("success", "skipped", 1)},
            ):
                result = invoke(**invalid)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(result.stdout)

            # A same-named file also has a Git object ID but cannot identify the app.
            git("update-index", "--force-remove", "mobile")
            Path(folder, "mobile").write_text("fixture")
            git("add", "mobile")
            git(
                "-c",
                "user.name=Test",
                "-c",
                "user.email=test@example.test",
                "commit",
                "-qm",
                "file",
            )
            result = invoke(GITHUB_SHA=git("rev-parse", "HEAD"))
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            self.assertIn("Release review stopped", result.stderr)

    def test_independent_approval_bindings(self):
        import subprocess

        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/ci.yml").read_text()
        # Execute only these fixed checks. A workflow change must be reviewed first.
        guards = [
            '[[ "$REQUESTED" =~ ^[0-9a-f]{64}$ ]] || exit 1',
            '[[ "$REVIEWED" == "$GITHUB_SHA:$REQUESTED" ]] || exit 1',
        ]
        sha, digest = "a" * 40, "b" * 64
        for job, dependency, environment, binding in (
            ("review", "receipt", "mobile-release-review", "MOBILE_REVIEW_BINDING"),
            (
                "production-approval",
                "review",
                "production-release-review",
                "PRODUCTION_REVIEW_BINDING",
            ),
        ):
            block = workflow.split(f"\n  {job}:\n", 1)[1].split("\n\n", 1)[0]
            self.assertIn(f"needs: {dependency}", block)
            self.assertIn(f"environment: {environment}", block)
            self.assertIn("permissions: {}", block)
            self.assertIn(
                "github.event_name == 'workflow_dispatch' && github.ref == 'refs/heads/main' && success()",
                block,
            )
            self.assertIn("REQUESTED: ${{ inputs.evidence_sha256 }}", block)
            self.assertIn("REVIEWED: ${{ vars." + binding + " }}", block)
            self.assertEqual(
                [line.strip() for line in block.split("run: |\n")[1].splitlines()][:2], guards
            )
            for requested, reviewed, valid in (
                (digest, sha + ":" + digest, True),
                (digest, "", False),
                (digest, "c" * 40 + ":" + digest, False),
                (digest, sha + ":" + "c" * 64, False),
                ("*", sha + ":*", False),
            ):
                result = subprocess.run(
                    ["bash", "-e", "-c", "\n".join(guards)],
                    check=False,
                    env={"GITHUB_SHA": sha, "REQUESTED": requested, "REVIEWED": reviewed},
                )
                self.assertEqual(result.returncode == 0, valid)
