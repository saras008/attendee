"""Offline deployment tests. No real Docker operations or database access."""

import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts import manual_verify as local
from scripts import production_compose as deploy

SHA = "a" * 40
MOBILE = "b" * 40
ORIGIN = "https://attendance.synthetic.internal"


class ManualApproval(TestCase):
    def test_signature_pins_both_revisions_and_origin(self):
        with tempfile.TemporaryDirectory() as temp:
            key = Path(temp, "test")
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
            signers = Path(temp, "allowed_signers")
            signers.write_text("attendance-release " + key.with_suffix(".pub").read_text())
            approval = Path(temp, "approval")
            approval.write_bytes(deploy.manual_payload(SHA, MOBILE, ORIGIN))
            subprocess.run(
                ["ssh-keygen", "-Y", "sign", "-f", key, "-n", "attendance-production-v1", approval],
                capture_output=True,
                check=True,
            )
            sig = approval.with_suffix(".sig")
            with patch.object(deploy, "SIGNERS", signers), patch.object(deploy, "check_signers"):
                deploy.verify_manual(sig, SHA, MOBILE, ORIGIN)
                for args in [
                    (MOBILE, MOBILE, ORIGIN),
                    (SHA, SHA, ORIGIN),
                    (SHA, MOBILE, ORIGIN + "2"),
                ]:
                    with self.assertRaises(deploy.Blocked):
                        deploy.verify_manual(sig, *args)
                signers.write_text("")
                with self.assertRaises(deploy.Blocked):
                    deploy.verify_manual(sig, SHA, MOBILE, ORIGIN)

    def test_no_signer_policy_symlink(self):
        with tempfile.TemporaryDirectory() as temp:
            policy = Path(temp, "signers")
            Path(temp, "other").touch()
            policy.symlink_to(Path(temp, "other"))
            with patch.object(deploy, "SIGNERS", policy), self.assertRaises(deploy.Blocked):
                deploy.check_signers()

    def test_local_failure_never_writes_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp, "approval")
            with (
                patch.object(local.sys, "platform", "linux"),
                patch.object(
                    local,
                    "output",
                    side_effect=["default", "unix:///var/run/docker.sock", "", "", "", ""],
                ),
                patch.object(local, "source", return_value=MOBILE),
                patch.object(
                    local.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "suite")
                ),
                self.assertRaises(subprocess.CalledProcessError),
            ):
                local.verify(SHA, ORIGIN, target)
            self.assertFalse(target.exists())

    def test_reject_remote_or_occupied_docker_before_running_suite(self):
        cases = [
            ["remote"],
            ["default", "tcp://docker.internal:2376"],
            ["default", "unix:///var/run/docker.sock", "existing"],
            ["default", "unix:///var/run/docker.sock", "", "volume"],
        ]
        for result in cases:
            with (
                self.subTest(result=result),
                tempfile.TemporaryDirectory() as tmp,
                patch.object(local.sys, "platform", "linux"),
                patch.object(local, "output", side_effect=result),
                patch.object(local.subprocess, "run") as suite,
                self.assertRaises(SystemExit),
            ):
                local.verify(SHA, ORIGIN, Path(tmp, "approval"))
            suite.assert_not_called()

    def test_manual_actions_use_existing_production_gates(self):
        model = {
            "services": {
                s: {"environment": {"DATABASE_BACKUP_KEY": "synthetic"}}
                for s in ("api", "database-backup", "database-restore")
            }
        }
        import json

        for mode in ("check", "initialize", "release"):
            args = [
                "deploy",
                mode,
                "--env-file",
                "unused",
                "--expected-origin",
                ORIGIN,
                "--manual-signature",
                "approval.sig",
                "--approved-revision",
                SHA,
            ]
            commands = []

            def run(command, commands=commands):
                commands.append(command)
                if "config" in command:
                    return json.dumps(model).encode()
                if "rev-parse" in command:
                    return SHA.encode()
                if "submodule" in command:
                    return f" {MOBILE} mobile".encode()
                return b""

            with (
                self.subTest(mode=mode),
                patch.object(sys, "argv", args),
                patch.object(deploy, "run", side_effect=run),
                patch.object(
                    deploy,
                    "read_env",
                    return_value={"APP_URL": ORIGIN, "PRODUCTION_DB_VOLUME": "vol"},
                ),
                patch.object(deploy, "credentials"),
                patch.object(
                    deploy, "validate", return_value=({"DATABASE_BACKUP_KEY": "synthetic"}, {})
                ) as validate,
                patch.object(deploy, "inspect_graph") as inspect,
                patch.object(deploy, "mobile_revision", return_value=MOBILE),
                patch.object(deploy, "verify_manual") as verify,
                patch.object(deploy, "evidence_json", side_effect=AssertionError),
            ):
                deploy.main()
                verify.assert_called_once_with(Path("approval.sig"), SHA, MOBILE, ORIGIN)
                self.assertEqual(
                    validate.call_args.args[0], "release" if mode == "release" else "primary"
                )
                inspect.assert_called_once()
                if mode == "check":
                    self.assertFalse(any("build" in cmd for cmd in commands))
                elif mode == "initialize":
                    self.assertEqual(commands[-1][-1], "slot")
                else:
                    self.assertTrue(commands[-1][-1].endswith("/health/ready"))
                commands.clear()
                verify.side_effect = deploy.Blocked("bad signature")
                with self.assertRaises(deploy.Blocked):
                    deploy.main()
                self.assertFalse(any("build" in cmd or "up" in cmd for cmd in commands))

    def test_missing_or_mixed_approval_cannot_deploy(self):
        from argparse import Namespace

        args = Namespace(approved_revision=SHA, manual_signature=None, ci_receipt=None)
        with (
            patch.object(deploy, "run", side_effect=[SHA.encode(), b""]),
            patch.object(deploy, "mobile_revision", return_value=MOBILE),
            self.assertRaisesRegex(deploy.Blocked, "CI receipt or manual signature"),
        ):
            deploy.authorize(args)
        with (
            patch.object(
                sys,
                "argv",
                [
                    "deploy",
                    "release",
                    "--env-file",
                    "unused",
                    "--ci-receipt",
                    "file",
                    "--manual-signature",
                    "other",
                ],
            ),
            patch.object(sys, "stderr"),
            self.assertRaises(SystemExit),
        ):
            deploy.main()
