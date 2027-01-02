"""Ticket 34's JSON must travel without manual edits to the field evaluator."""

import json
import unittest
from uuid import UUID

from app.services.pilot_rollout import Pilot, pilot
from tests import test_pilot_readiness


class HandoffTests(unittest.TestCase):
    def test_readiness_is_not_field_evidence(self):
        fixture = test_pilot_readiness.ReadinessTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        for valid in (True, False):
            if not valid:
                fixture.record["open_sev1"] = 1
            permit = fixture.check()
            self.assertEqual(permit["decision"], "approved" if valid else "hold")
            report = Pilot.model_validate_json(
                json.dumps({"permit": permit, "emergency_drill": None, "days": []})
            )
            result = pilot(report, UUID(permit["organization"]))
            self.assertEqual(result["decision"], "hold")
            self.assertIn("incomplete_14_days" if valid else "permit_34", result["blockers"])

    def test_uat_through_fourteen_days_and_expansion(self):
        from app.services.pilot_rollout import Expansion, expansion
        from tests.test_pilot_rollout import request

        fixture = test_pilot_readiness.ReadinessTests()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        permit = fixture.check()
        org = UUID(permit["organization"])
        data = request()
        data["pilot"]["permit"] = permit
        for day in data["pilot"]["days"]:
            day["candidate"] = permit["candidate"]
            day["metrics"]["organization"] = str(org)
            day["metrics"]["cohorts"][0]["build"] = permit["build"]

        def review():
            return expansion(Expansion.model_validate_json(json.dumps(data)), org)

        votes = data["approvals"]
        data["approvals"] = {}
        digest = review()["scope_sha256"]
        self.assertIsNotNone(digest, review()["blockers"])
        for vote in votes.values():
            vote["scope_sha256"] = digest
        data["approvals"] = votes
        self.assertEqual(review()["decision"], "review_only")
        for timestamp in (None, "2026-01-01T00:00:01Z", "2099-01-01T00:00:00Z"):
            data["pilot"]["permit"] = dict(permit, approved_at=timestamp)
            report = pilot(Pilot.model_validate_json(json.dumps(data["pilot"])), org)
            self.assertIn(
                "day_1:before_approval"
                if timestamp and timestamp.startswith("2026")
                else "permit_34",
                report["blockers"],
            )
            self.assertEqual(review()["decision"], "hold")
        for changes in ({"seconds": "13"}, {"blocker": "yes"}):
            fixture.rows[0].update(changes)
            fixture.save()
            revised = fixture.check()
            self.assertIsNone(revised["approved_at"])
            data["pilot"]["permit"] = revised
            self.assertEqual(review()["decision"], "hold")
