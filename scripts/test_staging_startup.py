"""Offline negative checks for the staging login preflight."""

import os
import secrets
import unittest
from unittest.mock import patch

from staging_startup import check_startup


class StagingPreflight(unittest.TestCase):
    def setUp(self):
        self.config = {
            "APP_ENV": "production",
            "APP_PROCESS": "dashboard_staging",
            "WEB_MFA_ENABLED": "true",
            "WEB_MFA_ORIGIN": "https://staging.attendance.test",
            "CORS_ORIGINS": "https://staging.attendance.test",
            "RECEIPT_STANDBY": "stage_receipts",
            "SECRET_KEY": secrets.token_hex(32),
            "DEVICE_WEB_BFF_KEY": secrets.token_hex(32),
            "BOOTSTRAP_ADMIN_EMAIL": "admin@dashboard-staging.example.org",
            "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_hex(32),
            "DATABASE_URL": f"postgresql+asyncpg://stage:{secrets.token_hex(32)}@stage-db:5432/attendance_staging",
            "REDIS_URL": f"redis://:{secrets.token_hex(32)}@stage-cache:6379/0",
        }

    def test_ambient_values_cannot_override_staging(self):
        with patch.dict(os.environ, WEB_MFA_ENABLED="false", RATE_LIMIT_ENABLED="false"):
            check_startup(self.config)
            self.assertEqual(os.environ["WEB_MFA_ENABLED"], "false")

    def test_invalid_settings_are_rejected_without_printing_credentials(self):
        for key, value in (
            ("WEB_MFA_ENABLED", "false"),
            ("WEB_MFA_EXTRA_ORIGIN", "https://another.example.test"),
            ("CORS_ORIGINS", "https://another.example.test"),
            ("DEVICE_WEB_BFF_KEY", self.config["SECRET_KEY"]),
            ("BOOTSTRAP_ADMIN_EMAIL", "admin@staging.attendance.test"),
            ("BOOTSTRAP_ADMIN_PASSWORD", secrets.token_hex(65)),
            ("RATE_LIMIT_ENABLED", "false"),
        ):
            with self.subTest(setting=key):
                with self.assertRaises(SystemExit) as failure:
                    check_startup({**self.config, key: value})
                self.assertEqual(str(failure.exception), "Staging isolation check failed (API settings)")


if __name__ == "__main__":
    unittest.main()
