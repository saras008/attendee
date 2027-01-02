"""Use disposable local files, mocked Docker queries, and an isolated shell for SSH."""

import base64
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import randomize as rand


class RandomizeTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.prod = self.root / "production.env"
        self.receipts = self.root / "storage/database-backup/.env.receipts"
        self.receipts.parent.mkdir(parents=True)
        self.old = (
            b"# keep\nAPP_ENV=production\nPRIMARY_BIND_IP=192.168.20.2\n"
            b"REPLICA_BIND_IP=192.168.20.3\nPRODUCTION_DB_VOLUME=test_db\n"
            b"CLIENT_PORTAL_ENABLED=true\nSTORAGE_SECRET_KEY=old\n"
            + b"".join(k.encode() + b"=old\n" for k in rand.HEX_KEYS)
        )
        self.dsn = b"CUTOVER_PUBLIC_KEY=keep\nRECEIPT_STANDBY_DSN=old\n"
        rand.atomic(self.prod, self.old)
        rand.atomic(self.receipts, self.dsn)
        self.enterContext(patch.multiple(rand, ETC=self.root, APP=self.root))
        self.docker = self.enterContext(patch.object(rand, "docker", return_value=[]))
        self.validate = self.enterContext(patch.object(rand, "validate"))

    def test_generate_once(self):
        rand.apply()
        data = rand.values(rand.read(self.prod))
        self.assertTrue(self.prod.read_bytes().startswith(b"# keep\n"))
        self.assertEqual(data["CLIENT_PORTAL_ENABLED"], "true")
        self.assertEqual(len({data[k] for k in rand.HEX_KEYS}), 11)
        for k in rand.HEX_KEYS:
            self.assertRegex(data[k], r"^[a-f0-9]{64}$")
        self.assertEqual(len(base64.b64decode(data["STORAGE_SECRET_KEY"], validate=True)), 32)
        receipt = rand.values(rand.read(self.receipts))
        self.assertEqual(receipt["CUTOVER_PUBLIC_KEY"], "keep")
        self.assertIn(
            data["ATTENDANCE_BACKUP_PASSWORD"] + "@192.168.20.3:5432",
            receipt["RECEIPT_STANDBY_DSN"],
        )
        self.assertEqual(rand.read(self.root / "before-randomize/production.env"), self.old)
        with self.assertRaises(SystemExit):
            rand.apply()
        with patch.object(rand, "remote") as remote:
            rand.sync()
            remote.assert_called_once_with(data["ATTENDANCE_REPLICA_PASSWORD"])

    def test_rollback(self):
        self.validate.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            rand.apply()
        self.assertEqual(rand.read(self.prod), self.old)
        self.assertEqual(rand.read(self.receipts), self.dsn)

    def test_volume_blocks_write(self):
        self.docker.return_value = ["test_db"]
        with self.assertRaises(SystemExit):
            rand.apply()
        self.assertEqual(rand.read(self.prod), self.old)
        self.validate.assert_not_called()

    def test_remote_write_and_retry(self):
        replica = self.root / "replica"
        replica.mkdir()
        (replica / "replica.pass").write_bytes(b"prev\n")
        self.prod.unlink()
        (self.root / "replica.env").write_text("REPLICA_BIND_IP=192.168.20.3\n")
        cmd = "docker() { :; }\n" + rand.REMOTE.replace("cd /etc/smart-attendance", "cd .")
        for check in ("1", "0", "0"):
            subprocess.run(
                ["bash", "-c", cmd],
                cwd=self.root,
                env=dict(os.environ, check_only=check),
                input=b"a" * 64 + b"\n",
                check=True,
            )
        self.assertEqual((replica / "replica.pass").read_bytes(), b"a" * 64 + b"\n")
        self.assertEqual((replica / "replica.pass.before-randomize").read_bytes(), b"prev\n")
