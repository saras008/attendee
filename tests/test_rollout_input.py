"""Operator CLI must not silently use the last value of conflicting evidence."""

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import pilot_rollout
from tests.test_pilot_rollout import DEMO_ORG, fixture, request


class RolloutInputTests(unittest.TestCase):
    def evaluate(self, ticket, raw):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "report.json")
            path.write_text(raw)
            argv = ["pilot_rollout", ticket, str(path), "--organization", str(DEMO_ORG)]
            with patch.object(sys, "argv", argv), redirect_stdout(io.StringIO()) as output:
                code = pilot_rollout.main()
            return code, json.loads(output.getvalue())

    def test_accepted_report_is_still_review_only(self):
        code, data = self.evaluate("04", json.dumps(fixture()))
        self.assertEqual((code, data["decision"]), (0, "review_only"))

    def test_old_permit_needs_fresh_export(self):
        for ticket, payload in (("04", fixture()), ("35", request())):
            with self.subTest(ticket=ticket):
                del payload.get("pilot", payload)["permit"]["approved_at"]
                code, report = self.evaluate(ticket, json.dumps(payload))
                self.assertNotEqual(code, 0)
                self.assertIn("permit_34", report["blockers"])

    def test_ambiguous_daily_review_is_refused_without_echo(self):
        for ticket, payload in (("04", fixture()), ("35", request())):
            with self.subTest(ticket=ticket):
                raw = json.dumps(payload).replace(
                    '"independent_review": true',
                    '"independent_review": false, "independent_review": true',
                    1,
                )
                code, data = self.evaluate(ticket, raw)
                self.assertEqual(code, 1)
                self.assertEqual(
                    data, {"decision": "hold", "blockers": ["missing_or_invalid_evidence"]}
                )
