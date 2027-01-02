"""Synthetic trusted staging handoff. No database or network."""

import hashlib
import io
import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4, uuid5

from scripts.pilot_receive import main, receive


class Handoff(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.org, self.namespace, site = uuid4(), uuid4(), str(uuid4())
        self.end = datetime.now(UTC)
        window = {
            "organization": str(self.org),
            "start": (self.end - timedelta(minutes=1)).isoformat(),
            "end": self.end.isoformat(),
        }
        cohort = {"site": site, "build": 7001}
        plan = window | {
            "participants": [cohort | {"employee": str(uuid4()), "namespace": str(self.namespace)}],
            "diagnostics": [],
            "checks": {},
        }
        (self.root / f"{self.org}.private.json").write_text(json.dumps(plan))
        self.target = self.root / f"{self.org}.{self.namespace}.client.json"
        self.data = window | {
            "source": "attempt_history",
            "cohorts": [
                cohort
                | {
                    "reported_at": self.end.isoformat(),
                    "submissions": [
                        {
                            "transaction": str(uuid5(self.namespace, "fixture")),
                            "submitted": self.end.isoformat(),
                            "outcome": "sent",
                        }
                    ],
                }
            ],
        }

    def deliver(self, payload, **overrides):
        return receive(
            self.root,
            self.org,
            overrides.get("namespace", self.namespace),
            io.BytesIO(payload),
            overrides.get("now", self.end),
        )

    def test_ack_repeat_conflict_and_restart(self):
        payload = json.dumps(self.data).encode()
        receipt = hashlib.sha256(payload).hexdigest()
        self.assertEqual(self.deliver(payload), receipt)
        self.assertEqual(self.deliver(payload), receipt)
        self.assertEqual(self.target.stat().st_mode & 0o777, 0o600)
        self.data["cohorts"][0]["submissions"][0]["outcome"] = "timeout"
        with self.assertRaisesRegex(ValueError, "conflicting"):
            self.deliver(json.dumps(self.data).encode())
        self.assertEqual(self.target.read_bytes(), payload)

    def test_expired_unknown_wrong_device_and_unsafe_directory(self):
        raw = json.dumps(self.data).encode()
        for override in ({"namespace": uuid4()}, {"now": self.end + timedelta(minutes=6)}):
            with self.assertRaises(ValueError):
                self.deliver(raw, **override)
        self.data["cohorts"][0]["build"] = 2
        with self.assertRaises(ValueError):
            self.deliver(json.dumps(self.data).encode())
        self.root.chmod(0o755)
        with self.assertRaises(ValueError):
            self.deliver(raw)
        self.assertFalse(self.target.exists())

    def test_existing_symlink_and_malformed_data_never_write(self):
        for invalid in (b"{}", b'{"x":1,"x":2}', b"X" * (4 * 1024**2 + 1)):
            with self.assertRaises(ValueError):
                self.deliver(invalid)
        other = self.root / "other"
        self.target.symlink_to(other)
        with self.assertRaises(OSError):
            self.deliver(json.dumps(self.data).encode())
        self.assertFalse(other.exists())

    def test_production_refuses_even_valid_arguments(self):
        argv = [
            "pilot_receive",
            "--source",
            str(self.root),
            "--organization",
            str(self.org),
            "--namespace",
            str(self.namespace),
        ]
        with (
            patch("sys.argv", argv),
            patch.dict("os.environ", APP_ENV="production"),
            patch("sys.stderr", io.StringIO()),
            self.assertRaises(SystemExit) as error,
        ):
            main()
        self.assertEqual(error.exception.code, 2)
        self.assertFalse(self.target.exists())
