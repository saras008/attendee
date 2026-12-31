import unittest
from itertools import cycle

from scripts.mobile_uat import DEVICES, evaluate, template

BUILD = "staging:" + "a" * 64


class UatTests(unittest.TestCase):
    def setUp(self):
        self.rows = template(BUILD)
        devices = cycle(sorted(DEVICES))
        for idx, row in enumerate(self.rows):
            row.update(
                result="pass",
                help="no",
                blocker="no",
                seconds="12",
                device=next(devices),
                evidence=f"EV-{idx:04d}",
            )
        self.routine = [r for r in self.rows if r["task"].startswith("U")]

    def test_complete(self):
        self.assertEqual(len(self.rows), 63)
        self.assertEqual(len({r["participant"] for r in self.routine}), 14)
        self.assertTrue(evaluate(BUILD, self.rows)["criteria_met"])

    def test_threshold_and_retries(self):
        self.routine[0]["help"] = "yes"
        self.assertTrue(evaluate(BUILD, self.rows)["criteria_met"])
        self.routine[1]["result"] = "fail"
        self.rows.append(
            {**self.routine[1], "attempt": "2", "result": "pass", "evidence": "EV-1234"}
        )
        report = evaluate(BUILD, self.rows)
        self.assertEqual(report["routine_independent"], 26)
        self.assertEqual(report["repeat_evidence"], ["EV-1234"])
        self.assertFalse(report["criteria_met"])

    def test_critical_and_blocker(self):
        for values in [{"result": "fail"}, {"blocker": "yes"}]:
            rows = [{**self.rows[0], **values}, *self.rows[1:]]
            self.assertFalse(evaluate(BUILD, rows)["criteria_met"])

    def test_missing_device_class(self):
        for row in self.rows:
            row["device"] = "entry-3"
        self.assertFalse(evaluate(BUILD, self.rows)["criteria_met"])

    def test_invalid_or_mixed_records(self):
        for values in [
            {"candidate": "staging:" + "b" * 64},
            {"seconds": "0"},
            {"evidence": "EV-0001"},
            {"evidence": "free text"},
            {"result": ""},
            {"attempt": "2"},
            {"participant": "Staff-1"},
            {"task": "T20"},
            {"device": "web"},
            {"help": "unknown"},
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                evaluate(BUILD, [{**self.rows[0], **values}, *self.rows[1:]])

    def test_missing_reminder_and_duplicate(self):
        with self.assertRaises(ValueError):
            evaluate(BUILD, [r for r in self.rows if r["task"] != "T11a"])
        with self.assertRaises(ValueError):
            evaluate(BUILD, [*self.rows, {**self.rows[0], "evidence": "EV-9999"}])

    def test_csv_roundtrip_and_incomplete_exit(self):
        import csv
        import subprocess
        import sys
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results.csv"

            def run(action):
                return subprocess.run(
                    [sys.executable, "scripts/mobile_uat.py", action, BUILD, path],
                    capture_output=True,
                    check=False,
                ).returncode

            self.assertEqual(run("init"), 0)
            self.assertEqual(run("init"), 2)
            self.assertEqual(run("check"), 2)
            with path.open(newline="") as source:
                header = next(csv.reader(source))
            for result, code in (("pass", 0), ("fail", 1)):
                self.rows[0]["result"] = result
                with path.open("w", newline="") as output:
                    writer = csv.DictWriter(output, fieldnames=header)
                    writer.writeheader()
                    writer.writerows(self.rows)
                self.assertEqual(run("check"), code)
