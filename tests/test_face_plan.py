"""Synthetic groups only, without the application or a database."""

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.biometrics.evaluation import METRICS, evaluate_plan, main


class FacePlanTests(unittest.TestCase):
    def setUp(self):
        self.plan = {
            "configuration": "a" * 64,
            "groups": ["G001", "G002"],
            "minimum_trials": dict.fromkeys(METRICS, 100),
            "limits": dict.fromkeys(METRICS, 0.04),
        }
        self.sample = {
            "configuration": "a" * 64,
            "groups": {
                name: {
                    "counts": {metric: [0, 100] for metric in METRICS},
                    "unresolved_captures": 0,
                    "unresolved_reviews": 0,
                }
                for name in self.plan["groups"]
            },
        }

    def test_matching_groups_are_only_for_review(self):
        report = evaluate_plan(self.plan, self.sample)
        self.assertEqual(report["decision"], "review_only")
        self.assertEqual(set(report["groups"]), set(self.plan["groups"]))
        self.assertEqual(report["blockers"], [])
        self.assertNotIn(self.plan["configuration"], json.dumps(report))

    def test_large_group_cannot_hide_small_group_or_bad_liveness(self):
        self.sample["groups"]["G001"]["counts"]["apcer_screen"] = [0, 1000000]
        self.sample["groups"]["G002"]["counts"]["apcer_screen"] = [1, 100]
        self.sample["groups"]["G002"]["counts"]["frr"] = [0, 99]
        report = evaluate_plan(self.plan, self.sample)
        self.assertEqual(report["decision"], "hold")
        self.assertCountEqual(report["blockers"], ["G002.apcer_screen.limit", "G002.frr.sample"])

    def test_unresolved_captures_and_reviews_cannot_be_silently_excluded(self):
        for field in ["unresolved_captures", "unresolved_reviews"]:
            with self.subTest(field=field):
                self.sample["groups"]["G001"][field] = 1
                report = evaluate_plan(self.plan, self.sample)
                self.assertIn("G001." + field, report["blockers"])
                self.assertEqual(report["decision"], "hold")

    def test_configuration_and_groups_must_match(self):
        for change in [{"configuration": "b" * 64}, {"groups": {}}, {"employee": "redacted"}]:
            with self.assertRaises(ValueError):
                evaluate_plan(self.plan, {**self.sample, **change})
        for change in [
            {"groups": ["G001", "G001", "G002"]},
            {"limits": None},
            {"groups": []},
            {"minimum_trials": dict.fromkeys(METRICS, True)},
        ]:
            with self.assertRaises(ValueError):
                evaluate_plan({**self.plan, **change}, self.sample)

    def test_sensitive_or_invalid_fields_are_rejected(self):
        group = self.sample["groups"]["G001"]
        for change in [
            {"email": "synthetic"},
            {"unresolved_reviews": -1},
            {"unresolved_captures": False},
        ]:
            self.sample["groups"]["G001"] = {**group, **change}
            with self.assertRaises(ValueError):
                evaluate_plan(self.plan, self.sample)
        self.sample["groups"] = {"synthetic": group}
        self.plan["groups"] = ["synthetic"]
        with self.assertRaises(ValueError):
            evaluate_plan(self.plan, self.sample)

    def test_cli_rejects_duplicate_json_without_echoing_values(self):
        counts = json.dumps(self.sample["groups"]["G001"]["counts"])
        raw = '{"counts": "private", "counts":' + counts + "}"
        with patch("sys.stdin", io.StringIO(raw)), patch("sys.stderr", io.StringIO()) as err:
            self.assertEqual(main([]), 2)
            self.assertNotIn("private", err.getvalue())

    def test_cli_status_keeps_legacy_report_and_separates_hold_from_invalid(self):
        def status(args, payload, expected):
            with (
                patch("sys.stdin", io.StringIO(json.dumps(payload))),
                patch("sys.stdout", io.StringIO()) as out,
            ):
                self.assertEqual(main(args), expected)
                return json.loads(out.getvalue())

        old = status([], {"counts": self.sample["groups"]["G001"]["counts"]}, 0)
        self.assertEqual(set(old), set(METRICS))
        with tempfile.TemporaryDirectory() as folder:
            plan = Path(folder, "plan.json")
            plan.write_text(json.dumps(self.plan))
            args = ["--plan", str(plan)]
            self.assertEqual(status(args, self.sample, 0)["decision"], "review_only")
            self.sample["groups"]["G001"]["unresolved_captures"] = 1
            self.assertEqual(status(args, self.sample, 1)["decision"], "hold")
