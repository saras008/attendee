"""Exercise the real staging Dart formatter against the worker's input schema."""

import hashlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path
from uuid import UUID, uuid4, uuid5

from app.services.pilot_feed import ClientWindow
from app.services.pilot_sources import Observations, Participant
from scripts.pilot_feed import participant_windows
from scripts.pilot_receive import receive

MOBILE = Path(__file__).resolve().parents[1] / "mobile"
NAMESPACE = "30ea13fc-4609-4d61-885e-fee91ba65c40"


class HistoryContract(unittest.TestCase):
    def test_retry_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp, "history.dart")
            script.write_text(f"""
import 'package:uuid/uuid.dart';
import '{(MOBILE / "tool/pilot_history.dart").as_uri()}';

void main() {{
  final tx = const Uuid().v5('{NAMESPACE}', 'idem-signed');
  final start = DateTime.utc(2026, 12, 1);
  print(pilotClientJson(
    organization: '9a19716a-e969-48f2-a5cc-47844d84eed7',
    start: start,
    end: start.add(const Duration(minutes: 10)),
    cohorts: {{
      (site: '2ee728c8-edc9-4f93-80cf-e21fc6a54122', build: 7001): [
        for (final (i, outcome) in ['timeout', 'sent'].indexed)
          {{
            'transaction': tx,
            'submitted': start.add(Duration(minutes: i)).toIso8601String(),
            'outcome': outcome,
          }},
      ],
    }},
    eligibleSync: {{tx: start.add(const Duration(seconds: 30))}},
  ));
}}
""")
            output = subprocess.check_output(
                ["dart", "--packages=.dart_tool/package_config.json", str(script)],
                cwd=MOBILE,
                timeout=60,
            )
        window = ClientWindow.model_validate_json(output)
        (cohort,) = window.cohorts
        first, retry = cohort.submissions
        self.assertEqual(first.transaction, uuid5(UUID(NAMESPACE), "idem-signed"))
        self.assertEqual(first.transaction, retry.transaction)
        self.assertEqual((first.outcome, retry.outcome), ("timeout", "sent"))
        self.assertLess(first.submitted, first.eligible_sync)
        self.assertLess(first.eligible_sync, retry.submitted)
        self.assertIsNone(retry.eligible_sync)
        self.assertIsNone(cohort.diagnostics)
        self.assertNotIn(b"idem-signed", output)

        # Validate the actual bytes from Dart, without the print() line ending.
        payload = output.rstrip(b"\r\n")
        org = window.organization
        member = Participant(
            namespace=UUID(NAMESPACE), employee=uuid4(), site=cohort.site, build=cohort.build
        )
        plan = Observations(
            organization=org,
            start=window.start,
            end=window.end,
            participants=[member],
            checks={},
            diagnostics=[],
        )
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / f"{org}.private.json").write_text(plan.model_dump_json())
            for _ in range(2):
                receipt = receive(folder, org, member.namespace, io.BytesIO(payload), window.end)
                self.assertEqual(receipt, hashlib.sha256(payload).hexdigest())
            merged, owners = participant_windows(folder, plan, org, {(member.site, member.build)})
            self.assertEqual(merged, window)
            self.assertEqual(owners, {first.transaction: member.employee})
