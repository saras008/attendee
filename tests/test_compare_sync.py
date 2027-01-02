import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from scripts.compare_sync import assess, snapshot, wait_for_idle


class ComparisonTests(unittest.TestCase):
    def test_snapshot_carries_launcher_dependencies_without_secrets(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory, "source")
            output = Path(directory, "output")
            required = (
                "docker/receipt.sh",
                "docker/cluster-pgbouncer.sh",
                "pyproject.toml",
                ".github/workflows/ci.yml",
                "docker-compose.yml",
                "docker-compose.prod.yml",
                "docker-compose.primary-tls.yml",
                "docker-compose.alert-relay.yml",
                "scripts/test-isolated.sh",
            )
            for folder in ("app", "tests", "migrations"):
                (source / folder).mkdir(parents=True)
            for name in (*required, ".env", "app/.env.local", "docker-compose.private.yml"):
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("synthetic")
            with patch("scripts.compare_sync.ROOT", source):
                snapshot(output)
            self.assertEqual(
                {str(p.relative_to(output)) for p in output.rglob("*") if p.is_file()},
                set(required),
            )

    def test_wait_restarts_on_unknown_or_busy(self):
        check = Mock(side_effect=[0, 0, None, 0, 1, 0, 0, 0])
        wait_for_idle(check, Mock(), 8)
        self.assertEqual(check.call_count, 8)
        with self.assertRaises(RuntimeError):
            wait_for_idle(lambda: 1, Mock(), 2)

    def setUp(self):
        self.rows = [
            {
                "overlap": 0,
                "monitor_errors": 0,
                "exit_code": 0,
                "observations": {
                    "registered": 1000,
                    "concurrency": 8,
                    "people": 300,
                    "unique_received": 300,
                    "retries": 300,
                    "success_ratio": 1,
                    "not_started": 0,
                    "retry_schedule": "inline",
                    "burst_pool": pool,
                    "sync_p95_ms": 60000,
                    "drain_with_retries_s": 600,
                },
            }
            for pool in ({"peak": 8}, None)
        ]

    def test_no_partial_success(self):
        self.assertEqual(assess(self.rows), "local_pass")
        self.assertEqual(assess(self.rows[:1]), "incomplete")
        self.assertEqual(assess(self.rows[::-1]), "hold")
        self.assertEqual(assess(self.rows[::-1], standard_first=True), "local_pass")
        self.assertEqual(assess(self.rows, standard_first=True), "hold")
        for key in ("overlap", "monitor_errors", "exit_code"):
            with self.subTest(key=key):
                self.assertNotEqual(
                    assess([self.rows[0], dict(self.rows[1], **{key: 1})]), "local_pass"
                )

    def test_gate_requires_every_transaction_and_the_original_schedule(self):
        for key, value in (
            ("sync_p95_ms", 60001),
            ("drain_with_retries_s", 601),
            ("retries", 299),
            ("unique_received", 299),
            ("retry_schedule", "after_first_pass"),
        ):
            with self.subTest(key=key):
                bad = self.rows[0].copy()
                bad["observations"] = {**bad["observations"], key: value}
                self.assertEqual(assess([bad, self.rows[1]]), "hold")
