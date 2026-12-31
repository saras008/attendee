import unittest
from concurrent.futures import ThreadPoolExecutor
from subprocess import CompletedProcess
from unittest.mock import Mock

from scripts.scale_mobile import run_tiers, schedule


class TierTests(unittest.TestCase):
    def test_failure_blocks_higher_tiers(self):
        run = Mock(side_effect=[CompletedProcess([], 0), CompletedProcess([], 1)])
        self.assertEqual(run_tiers(run), 1)
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][-2:], ["--scale-capacity", "1000"])

    def test_exact_order_without_external_targets(self):
        run = Mock(return_value=CompletedProcess([], 0))
        self.assertEqual(run_tiers(run), 0)
        self.assertEqual(
            [c.args[0][2:] for c in run.call_args_list],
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

    def test_failed_first_pass_stops_retry_phase(self):
        retry = Mock()

        def send(item):
            if not item:
                raise ValueError("failed")
            return item, retry

        with ThreadPoolExecutor(1) as pool, self.assertRaises(ValueError):
            schedule(pool, [1, 0], send, first_pass=True)
        retry.assert_not_called()
