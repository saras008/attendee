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
