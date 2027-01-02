import json
import unittest
from unittest.mock import patch
from uuid import uuid4

from scripts.pilot_feed import main


class WatchTest(unittest.TestCase):
    def test_watch_deduplicates_reports_recovers_and_never_logs_raw_errors(self):
        argv = [
            "pilot_feed",
            "--organization",
            str(uuid4()),
            "--cohort",
            f"{uuid4()}/1",
            "--source",
            "input",
            "--output",
            "output",
            "--watch",
        ]
        fresh = {"changed": False, "metrics_hold": False}
        stale = {"changed": False, "metrics_hold": True}
        error = ValueError("private")
        sequence = [dict(fresh, changed=True), fresh, stale, error, error, stale]
        with (
            patch("sys.argv", argv),
            patch("scripts.pilot_feed.publish", side_effect=sequence),
            patch("scripts.pilot_feed.time.sleep", side_effect=[None] * 5 + [KeyboardInterrupt]),
            patch("builtins.print") as log,
            self.assertRaises(KeyboardInterrupt),
        ):
            main()
        self.assertEqual(
            [json.loads(call.args[0]) for call in log.call_args_list],
            [sequence[0], stale, {"published": False, "check_sources": True}, stale],
        )

    def test_database_failure_hides_sql_parameters(self):
        argv = [
            "pilot_feed",
            "--organization",
            str(uuid4()),
            "--cohort",
            f"{uuid4()}/1",
            "--source",
            "input",
            "--output",
            "output",
            "--database",
        ]
        with (
            patch("sys.argv", argv),
            patch("scripts.pilot_feed.from_database", side_effect=RuntimeError("private SQL")),
            patch("builtins.print") as log,
        ):
            self.assertEqual(main(), 2)
        log.assert_called_once_with('{"published":false,"check_sources":true}', flush=True)


class ParticipantWindows(unittest.TestCase):
    def test_windows_are_complete_scoped_and_do_not_split_one_transaction(self):
        from datetime import UTC, datetime, timedelta
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from uuid import uuid5

        from app.services.pilot_sources import Observations, Participant
        from scripts.pilot_feed import participant_windows

        org, site = uuid4(), uuid4()
        end = datetime.now(UTC)
        start = end - timedelta(minutes=1)
        scope = {(site, 7)}
        members = [
            Participant(namespace=uuid4(), site=site, employee=uuid4(), build=7) for _ in range(2)
        ]
        plan = Observations(
            organization=org, start=start, end=end, participants=members, checks={}, diagnostics=[]
        )

        def write(folder, member, namespace, **changes):
            row = {
                "transaction": str(uuid5(namespace, "synthetic")),
                "submitted": start.isoformat(),
                "outcome": "timeout",
            }
            cohort = {
                "site": str(site),
                "build": 7,
                "reported_at": end.isoformat(),
                "submissions": [row, row | {"outcome": "sent", "submitted": end.isoformat()}],
            }
            payload = {
                "organization": str(org),
                "start": start.isoformat(),
                "end": end.isoformat(),
                "source": "attempt_history",
                "cohorts": [cohort | changes],
            }
            (folder / f"{org}.{member.namespace}.client.json").write_text(json.dumps(payload))

        with TemporaryDirectory() as temp:
            folder = Path(temp)
            first, second = members
            write(folder, first, first.namespace)
            with self.assertRaises(FileNotFoundError):
                participant_windows(folder, plan, org, scope)
            for change in (
                {"site": str(uuid4())},
                {"build": 8},
                {"reported_at": start.isoformat()},
            ):
                write(folder, second, second.namespace, **change)
                with self.assertRaises(ValueError):
                    participant_windows(folder, plan, org, scope)
            write(folder, second, first.namespace)
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                participant_windows(folder, plan, org, scope)
            write(folder, second, second.namespace)
            window, owners = participant_windows(folder, plan, org, scope)
            self.assertEqual(len(window.cohorts), 1)
            self.assertEqual(len(window.cohorts[0].submissions), 4)
            for member in members:
                self.assertEqual(owners[uuid5(member.namespace, "synthetic")], member.employee)
