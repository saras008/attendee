"""Deployment graph checks on synthetic values only, without loading app settings."""

import secrets
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import production_compose as deploy
from scripts.check_receipt_stack import evidence_json, validate_backup


class DeploymentIdentity(TestCase):
    def setUp(self):
        origin = "https://attendance.griyaresikmandiri.com"
        key = secrets.token_urlsafe(32)
        admin = {
            "BOOTSTRAP_ADMIN_EMAIL": "ops@synthetic.internal",
            "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_urlsafe(32),
        }
        self.env = {"APP_URL": origin, "DEVICE_WEB_BFF_KEY": key, **admin}
        self.services = {
            "api": {
                "environment": {
                    "WEB_MFA_ENABLED": "true",
                    "WEB_MFA_ORIGIN": origin,
                    "CORS_ORIGINS": origin,
                    "DEVICE_WEB_BFF_KEY": key,
                }
            },
            "nginx": {"environment": {"APP_URL": origin}},
            "migrate": {"environment": admin},
            "web": {
                "build": {"args": {"NEXT_PUBLIC_APP_URL": origin}},
                "environment": {
                    "APP_URL": origin,
                    "NEXT_PUBLIC_APP_URL": origin,
                    "DEVICE_WEB_BFF_KEY": key,
                    "COOKIE_SECURE": "true",
                    "COOKIE_SAME_SITE": "lax",
                    "BACKEND_ORIGIN": "http://api:8000",
                    "BACKEND_BASE_PATH": "/api/v1",
                },
            },
        }

    def test_login_graph_drift(self):
        deploy.inspect_login(self.services, self.env)
        for service, key in [
            ("api", "WEB_MFA_ORIGIN"),
            ("api", "WEB_MFA_EXTRA_ORIGIN"),
            ("api", "WEB_MFA_ENABLED"),
            ("api", "CORS_ORIGINS"),
            ("api", "DEVICE_WEB_BFF_KEY"),
            ("web", "DEVICE_WEB_BFF_KEY"),
            ("web", "COOKIE_SECURE"),
            ("web", "COOKIE_SAME_SITE"),
            ("web", "NEXT_PUBLIC_APP_URL"),
            ("web", "BACKEND_ORIGIN"),
            ("web", "BACKEND_BASE_PATH"),
            ("nginx", "APP_URL"),
            ("migrate", "BOOTSTRAP_ADMIN_EMAIL"),
            ("migrate", "BOOTSTRAP_ADMIN_PASSWORD"),
        ]:
            with (
                self.subTest(service=service, key=key),
                patch.dict(self.services[service]["environment"], {key: "false"}),
                self.assertRaises(deploy.Blocked) as error,
            ):
                deploy.inspect_login(self.services, self.env)
            self.assertNotIn(self.env["DEVICE_WEB_BFF_KEY"], str(error.exception))
        self.services["web"]["build"]["args"]["NEXT_PUBLIC_APP_URL"] += "/"
        with self.assertRaises(deploy.Blocked):
            deploy.inspect_login(self.services, self.env)

    def test_mobile_revision_requires_gitlink_at_reviewed_commit(self):
        revision = "a" * 40
        mobile = "b" * 40
        for kind in ("100644 blob", "040000 tree", "160000 commit"):
            entry = f"{kind} {mobile}\tmobile\n".encode()
            with patch.object(deploy, "run", side_effect=[mobile.encode(), entry]) as run:
                if kind == "160000 commit":
                    self.assertEqual(deploy.mobile_revision(revision), mobile)
                else:
                    with self.assertRaisesRegex(deploy.Blocked, "submodule commit"):
                        deploy.mobile_revision(revision)
                run.assert_called_with(["git", "ls-tree", revision, "--", "mobile"])

    def test_server_actions_require_independent_origin(self):
        for mode in ("initialize", "release"):
            with (
                self.subTest(mode=mode),
                patch.object(sys, "argv", ["production_compose", mode, "--env-file", "fixture"]),
                patch.object(deploy, "read_env", return_value=self.env),
                patch.object(deploy, "credentials"),
                patch.object(deploy, "validate") as validate,
                patch.object(deploy, "run") as run,
            ):
                with self.assertRaisesRegex(deploy.Blocked, "approved origin required"):
                    deploy.main()
                validate.assert_not_called()
                run.assert_not_called()

    def test_expected_origin_checked_before_render(self):
        with (
            patch.object(
                sys,
                "argv",
                [
                    "production_compose",
                    "check",
                    "--env-file",
                    "fixture",
                    "--expected-origin",
                    "https://other.synthetic.internal",
                ],
            ),
            patch.object(deploy, "read_env", return_value=self.env),
            patch.object(deploy, "credentials"),
            patch.object(deploy, "run") as run,
        ):
            with self.assertRaisesRegex(deploy.Blocked, "origin mismatch"):
                deploy.main()
            run.assert_not_called()

    def test_restore_job_requires_explicit_profile_and_pinned_ca(self):
        password = secrets.token_urlsafe(32)
        settings = {
            "RECEIPT_STANDBY": "fixture",
            "ATTENDANCE_BACKUP_PASSWORD": secrets.token_urlsafe(32),
        }
        env = dict(settings, PRIMARY_SECRET_DIR="/isolated", POSTGRES_PASSWORD=password)
        mount = {
            "target": "/run/standby-ca.crt",
            "type": "bind",
            "read_only": True,
            "source": "/isolated/standby-ca.crt",
        }
        job = {
            "environment": dict(
                settings,
                APP_ENV="production",
                DATABASE_URL=f"postgresql+asyncpg://attendance:{password}@postgres:5432/attendance",
            ),
            "volumes": [mount],
            "profiles": ["restore"],
            "command": ["--restore-once"],
            "restart": "no",
            "read_only": True,
        }
        services = {"database-restore": job}
        deploy.inspect_restore(services, env)
        for target, change in [
            (mount, {"read_only": False}),
            (mount, {"source": "/other/standby-ca.crt"}),
            (job, {"profiles": []}),
            (job, {"restart": "always"}),
            (job, {"command": []}),
            (job["environment"], {"RECEIPT_STANDBY": "other"}),
            (job["environment"], {"DATABASE_URL": "other"}),
        ]:
            with patch.dict(target, change), self.assertRaises(deploy.Blocked):
                deploy.inspect_restore(services, env)

    def test_bootstrap_uses_the_actual_login_schema_without_echoing_input(self):
        env = {
            "PYTHONPATH": str(deploy.ROOT),
            "APP_ENV": "test",
            "SECRET_KEY": secrets.token_urlsafe(32),
            "DATABASE_URL": "postgresql+asyncpg://invalid@127.0.0.1:1/attendance_test",
            "REDIS_URL": "redis://127.0.0.1:1/0",
            "BOOTSTRAP_ADMIN_PASSWORD": secrets.token_urlsafe(32),
        }
        with TemporaryDirectory() as tmp:
            for email, ok in [
                ("owner@synthetic.internal", True),
                ("bad..email@synthetic.internal", False),
            ]:
                result = subprocess.run(
                    [sys.executable, "-c", deploy.runtime_probe("migrate")],
                    env=dict(env, HOME=tmp, BOOTSTRAP_ADMIN_EMAIL=email),
                    cwd=tmp,
                    check=False,
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                self.assertEqual(result.returncode == 0, ok)
                self.assertNotIn(email, result.stdout + result.stderr)
                self.assertNotIn(env["BOOTSTRAP_ADMIN_PASSWORD"], result.stdout + result.stderr)
                if not ok:
                    self.assertIn("Invalid bootstrap login", result.stderr)

    def test_contradictory_receipts_are_refused(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "receipt.json")
            path.write_text('{"jobs":{"recovery":{"result":"failure","result":"success"}}}')
            with self.assertRaisesRegex(ValueError, "duplicate"):
                evidence_json(path)
            path.write_text('{"status":"error","status":"ok"}')
            path.chmod(0o600)
            with self.assertRaisesRegex(ValueError, "duplicate"):
                validate_backup(path, datetime.now(UTC))
