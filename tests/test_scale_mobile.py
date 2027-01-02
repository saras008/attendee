import json
import subprocess
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import CompletedProcess
from unittest.mock import Mock, patch

from scripts.scale_mobile import p95_seconds, qualified, qualify_http, run_tiers, schedule


def standard(accounts, **changes):
    count = {50: 50, 1000: 300, 5000: 1500, 10000: 3000}[accounts]
    return json.dumps(
        {
            "registered": accounts,
            "people": count,
            "retries": count,
            "unique_received": count,
            "success_ratio": 1,
            "retry_schedule": "inline",
            "sync_p95_ms": 60000,
            "drain_with_retries_s": 600,
            "burst_pool": None,
            "not_started": 0,
            "concurrency": 8,
        }
        | changes
    )


class TierTests(unittest.TestCase):
    def test_standard_tiers_require_one_complete_result(self):
        valid = standard(50)
        for invalid in (
            None,
            "",
            "1 skipped",
            valid + "\n" + valid,
            valid.replace('"people": 50', '"people": 0, "people": 50'),
            standard(50, not_started=False),
            standard(50, concurrency=1),
            standard(50, burst_pool={}),
            standard(50, success_ratio=True),
            standard(50, retry_schedule="after_first_pass"),
            standard(50, sync_p95_ms=60001),
        ):
            with self.subTest(invalid=invalid):
                run = Mock(return_value=CompletedProcess([], 0, invalid))
                self.assertEqual(run_tiers(run), 1)
                run.assert_called_once()

    def test_threshold_is_applied_before_rounding(self):
        at_limit = [60.0] * 19 + [61.0]
        over = [60.00004] * 19 + [61.0]
        self.assertEqual(p95_seconds(at_limit), 60)
        self.assertGreater(p95_seconds(over), 60)
        self.assertEqual(round(p95_seconds(over) * 1000, 1), 60000.0)
        self.assertEqual(p95_seconds([*at_limit, 61.0]), 61)

    @patch("pathlib.Path.read_text", return_value="exit 1")
    def test_failure_blocks_higher_tiers(self, launcher):
        run = Mock(side_effect=[CompletedProcess([], 0, standard(50)), CompletedProcess([], 1)])
        self.assertEqual(run_tiers(run), 1)
        launcher.assert_called_once_with()
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][-2:], ["--scale-capacity", "1000"])

    @patch("pathlib.Path.read_text", return_value="exit 0")
    def test_exact_order_without_external_targets(self, launcher):
        run = Mock(
            side_effect=[CompletedProcess([], 0, standard(n)) for n in (50, 1000, 5000, 10000)]
        )
        self.assertEqual(run_tiers(run), 0)
        launcher.assert_called_once_with()
        previous = run.call_args_list[0].args[0][:4]
        self.assertEqual(previous[:2], ["bash", "-c"])
        self.assertEqual(previous[2:], ["exit 0", "scripts/test-isolated.sh"])
        self.assertTrue(all(c.args[0][:4] == previous for c in run.call_args_list))
        self.assertEqual(
            [c.args[0][4:] for c in run.call_args_list],
            [
                ["--pilot-capacity"],
                ["--scale-capacity", "1000"],
                ["--scale-capacity", "5000"],
                ["--scale-capacity", "10000"],
            ],
        )


class SchedulingTests(unittest.TestCase):
    def test_control_and_first_pass_both_verify_all_accepted_events(self):
        for first_pass, order in [(False, [1, -1, 2, -2]), (True, [1, 2, -1, -2])]:
            calls = []

            def send(item, calls=calls):
                if item is None:
                    return None
                calls.append(item)
                return item, lambda: calls.append(-item)

            with ThreadPoolExecutor(1) as pool:
                self.assertEqual(schedule(pool, [1, None, 2], send, first_pass=first_pass), [1, 2])
            self.assertEqual(calls, order)

    def test_duplicate_check_failure_never_counts_as_success(self):
        def conflict():
            raise ValueError("mismatched receipt")

        for first_pass in (False, True):
            with ThreadPoolExecutor(2) as pool, self.assertRaisesRegex(ValueError, "mismatched"):
                schedule(pool, [1, 2], lambda item: (item, conflict), first_pass=first_pass)

    def test_failure_stops_queued_senders_but_never_hides_the_exception(self):
        calls = []

        def send(item):
            calls.append(item)
            raise RuntimeError("stop")

        with ThreadPoolExecutor(1) as pool, self.assertRaisesRegex(RuntimeError, "stop"):
            schedule(pool, range(100), send, first_pass=False)
        self.assertEqual(calls, [0])

    def test_failed_first_pass_stops_retry_phase(self):
        retry = Mock()

        def send(item):
            if not item:
                raise ValueError("failed")
            return item, retry

        with ThreadPoolExecutor(1) as pool, self.assertRaises(ValueError):
            schedule(pool, [1, 0], send, first_pass=True)
        retry.assert_not_called()


class HttpGateTests(unittest.TestCase):
    @staticmethod
    def summary(accounts, **changes):
        count = {50: 50, 1000: 300, 5000: 1500}[accounts]
        row = {
            "registered": accounts,
            "people": count,
            "retries": count,
            "unique_received": count,
            "success_ratio": 1,
            "retry_schedule": "inline",
            "sync_p95_ms": 60000,
            "drain_with_retries_s": 600,
            "within_limits": True,
            "production_equivalent": False,
            "redis_counters": count,
            "workers": [{"requests": count}] * 2,
        }
        row.update(changes)
        return json.dumps(row)

    def test_block_ambiguous_or_incomplete_results(self):
        ok = self.summary(50)
        for output in (
            "",
            "1 skipped",
            ok + "\n" + ok,
            '{"registered":',
            self.summary(50, retry_schedule="after_first_pass"),
            self.summary(50, within_limits=False),
            self.summary(50, sync_p95_ms=60000.1),
            self.summary(50, drain_with_retries_s=601),
            self.summary(50, workers=[]),
            self.summary(50, redis_counters=49),
            self.summary(50, unique_received=49),
            self.summary(50, success_ratio=0.99),
            self.summary(1000),
        ):
            with self.subTest(output=output):
                self.assertFalse(qualified(output, 50, http=True))

    def test_failed_standard_run_blocks_larger_http_tier(self):
        run = Mock(
            side_effect=[
                CompletedProcess([], 0, self.summary(50)),
                CompletedProcess([], 1, standard(1000)),
            ]
        )
        self.assertEqual(qualify_http(5000, run), 1)
        self.assertEqual(run.call_count, 2)

    def test_required_order(self):
        run = Mock(
            side_effect=[
                CompletedProcess([], 0, self.summary(50)),
                CompletedProcess([], 0, standard(1000)),
                CompletedProcess([], 0, self.summary(1000)),
                CompletedProcess([], 0, self.summary(5000)),
            ]
        )
        self.assertEqual(qualify_http(5000, run), 0)
        self.assertEqual(qualify_http(10000, run), 0)
        self.assertEqual(
            [call.args[0][-2:] for call in run.call_args_list],
            [
                ["--mobile-sync-http", "50"],
                ["--scale-capacity", "1000"],
                ["--mobile-sync-http", "1000"],
                ["--mobile-sync-http-through", "5000"],
            ],
        )

    def test_launcher_refuses_direct_escalation_or_skipped_qualification(self):
        # Substitute a failing interpreter and restrict PATH so no container
        # can be created even if launcher argument validation regresses.
        launcher = Path(__file__).resolve().parents[1] / "scripts/test-isolated.sh"
        if not launcher.is_file():
            self.skipTest("No shell launcher inside disposable fixture")
        for args, expected in [
            (["--mobile-sync-http", "5000"], 2),
            (["--mobile-sync-http", "10000"], 2),
            (["--mobile-sync-http", "1000", "--first-pass"], 2),
            (["--mobile-sync-http-through", "5000", "--first-pass"], 2),
            (["--mobile-sync-http-through", "5000"], 1),
            (["--mobile-sync-http-through", "10000"], 1),
        ]:
            with self.subTest(args=args):
                result = subprocess.run(
                    ["/bin/bash", launcher, *args],
                    env={"PYTHON": "/usr/bin/false", "PATH": "/usr/bin:/bin"},
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, expected)
