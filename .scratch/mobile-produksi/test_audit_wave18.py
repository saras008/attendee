import unittest

from audit_wave18 import check_measurements


class Measurements(unittest.TestCase):
    def setUp(self):
        self.data = {
            "production_equivalent": False,
            "standard_first": True,
            "result": "local_pass",
            "runs": [
                {
                    "exit_code": 0,
                    "samples": 1,
                    "overlap": 0,
                    "monitor_errors": 0,
                    "observations": {
                        "registered": 1000,
                        "people": 300,
                        "unique_received": 300,
                        "retries": 300,
                        "not_started": 0,
                        "concurrency": 8,
                        "burst_pool": pool,
                        "retry_schedule": "inline",
                        "sync_p95_ms": 60000,
                        "drain_with_retries_s": 600,
                        "success_ratio": 1.0,
                    },
                }
                for pool in (None, {"peak": 8})
            ],
        }

    def test_pool_cannot_override_standard(self):
        self.assertTrue(check_measurements(self.data))
        self.data["runs"][0]["observations"]["sync_p95_ms"] += 1
        with self.assertRaises(ValueError):
            check_measurements(self.data)
        self.data["result"] = "hold"
        self.assertFalse(check_measurements(self.data))

    def test_process_exit_overrides_rounded_metric(self):
        self.data["runs"][0]["exit_code"] = 1
        self.data["result"] = "hold"
        self.assertFalse(check_measurements(self.data))

    def test_reverse_uses_the_correct_measurement(self):
        self.data["runs"].reverse()
        self.data["standard_first"] = False
        self.assertTrue(check_measurements(self.data, standard_first=False))
        self.data["runs"][1]["exit_code"] = 1
        self.data["result"] = "hold"
        self.assertFalse(check_measurements(self.data, standard_first=False))

    def test_reject_overlap(self):
        self.data["runs"][0]["overlap"] = 1
        self.data["result"] = "inconclusive"
        self.assertFalse(check_measurements(self.data))

    def test_local_measurements_are_not_production(self):
        self.data["production_equivalent"] = True
        with self.assertRaises(ValueError):
            check_measurements(self.data)
