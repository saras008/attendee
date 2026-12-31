"""Synthetic offline checks. Uses no existing services, credentials or database."""

import base64
import json
import secrets
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.check_receipt_stack import read_env, validate, validate_backup


def secret(path, text):
    path.write_text(text)
    path.chmod(0o600)


def issue(directory, ip, peer):
    directory.mkdir(mode=0o700, exist_ok=True)
    subprocess.run(
        [
            "openssl",
            "req",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-x509",
            "-days",
            "2",
            "-subj",
            "/CN=receipt-drill",
            "-addext",
            f"subjectAltName=IP:{ip}",
            "-keyout",
            directory / "server.key",
            "-out",
            directory / "server.crt",
        ],
        capture_output=True,
        check=True,
        timeout=8,
    )
    (directory / "server.key").chmod(0o600)
    (peer / ("primary-ca.crt" if directory.name == "primary" else "standby-ca.crt")).write_bytes(
        (directory / "server.crt").read_bytes()
    )


class ReceiptChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = root = Path(temp.name)
        primary, replica = root / "primary", root / "replica"
        replica.mkdir(mode=0o700)
        issue(primary, "10.30.1.2", replica)
        issue(replica, "10.30.1.3", primary)
        secret(replica / "replica.pass", secrets.token_hex(32))
        secret(root / "token", secrets.token_hex(32))
        self.env = {
            "APP_ENV": "production",
            "PRIMARY_BIND_IP": "10.30.1.2",
            "REPLICA_BIND_IP": "10.30.1.3",
            "RECEIPT_STANDBY": "receipt_one",
            "PRIMARY_SECRET_DIR": str(primary),
            "REPLICA_SECRET_DIR": str(replica),
            "ATTENDANCE_BACKUP_PASSWORD": secrets.token_hex(32),
            "APP_URL": "https://attendance.invalid",
            "MONITOR_TLS_HOST": "attendance.invalid",
            "ALERT_RECEIVER": "https://alerts.invalid/intake",
            "ALERT_TOKEN_FILE": str(root / "token"),
        }
        worker = root / "storage/database-backup"
        worker.mkdir(parents=True)
        secret(
            worker / ".env",
            "DATABASE_BACKUP_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode(),
        )
        secret(
            worker / ".env.receipts",
            "CUTOVER_PUBLIC_KEY="
            + base64.b64encode(secrets.token_bytes(32)).decode()
            + "\nRECEIPT_STANDBY_DSN=postgresql://attendance_backup:"
            + self.env["ATTENDANCE_BACKUP_PASSWORD"]
            + "@10.30.1.3:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt",
        )
        self.path = root / "backups/health/health.json"
        self.path.parent.mkdir(parents=True)
        self.now = datetime.now(UTC)
        self.state = {
            "status": "ok",
            "cycle": secrets.token_hex(16),
            "verified": ["base", "config", "database", "objects", "wal"],
            "checked_at": self.now.isoformat(),
        }
        secret(self.path, json.dumps(self.state))

    def test_allowed(self):
        for mode in ("primary", "replica", "release"):
            validate(mode, self.env, self.root)

    def test_primary_refuses_bad_settings(self):
        for key, val in (
            ("APP_ENV", "development"),
            ("PRIMARY_BIND_IP", "0.0.0.0"),
            ("PRIMARY_BIND_IP", "10.30.1.7"),
            ("REPLICA_BIND_IP", "10.30.1.2"),
            ("REPLICA_BIND_IP", "203.0.113.4"),
            ("RECEIPT_STANDBY", "pg_unsafe"),
            ("ATTENDANCE_DB_CIDR", "10.30.1.0/24"),
            ("ATTENDANCE_DB_CIDR", "10.0.0.0/8"),
            ("ALERT_RECEIVER", "https://127.0.0.1/"),
            ("ALERT_RECEIVER", "http://alerts.invalid"),
            ("ALERT_RECEIVER", "https://attendance.invalid"),
            ("MONITOR_TLS_HOST", "wrong.invalid"),
            ("ATTENDANCE_BACKUP_PASSWORD", secrets.token_hex(32)),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate("primary", dict(self.env, **{key: val}), self.root)

    def test_replication_secret_is_private(self):
        (self.root / "replica/replica.pass").chmod(0o644)
        with self.assertRaises(ValueError):
            validate("replica", self.env, self.root)

    def test_release_refuses_missing_or_partial_state(self):
        self.path.unlink()
        with self.assertRaises(ValueError):
            validate("release", self.env, self.root)
        for changed in (
            {"status": "failed"},
            {"verified": ["database"]},
            {"cycle": ""},
            {"checked_at": (self.now + timedelta(seconds=10)).isoformat()},
            {"checked_at": (self.now - timedelta(hours=27)).isoformat()},
        ):
            secret(self.path, json.dumps(dict(self.state, **changed)))
            with self.assertRaises(ValueError):
                validate_backup(self.path, self.now)

    def test_no_settings_shadow_or_interpolation(self):
        env_file = self.root / "env"
        for value in ("D=abc\nD=x", "K=$OTHER", "NAME=foo #comment", "export KEY=abc"):
            secret(env_file, value)
            with self.assertRaises(ValueError):
                read_env(env_file)
        secret(env_file, "# ignored\nA=1\nB='2'")
        self.assertEqual(read_env(env_file), {"A": "1", "B": "2"})
