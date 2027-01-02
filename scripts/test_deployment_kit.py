import csv
import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.deployment_kit import GUIDES, ROOT, package, register


class DeploymentKitTests(unittest.TestCase):
    def test_blank_register_and_fixed_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp, "deployment.zip")
            package(output)
            with self.assertRaises(FileExistsError):
                package(output)
            with ZipFile(output) as archive:
                expected = {*GUIDES, "MULAI.md", "keputusan.csv", "checklist.md"}
                self.assertEqual(set(archive.namelist()), expected | {"SHA256SUMS"})
                for line in archive.read("SHA256SUMS").decode().splitlines():
                    checksum, name = line.split("  ")
                    expected.remove(name)
                    self.assertEqual(hashlib.sha256(archive.read(name)).hexdigest(), checksum)
                self.assertFalse(expected)
                data = archive.read("keputusan.csv").decode("utf-8-sig")
                rows = list(csv.DictReader(io.StringIO(data)))
                self.assertEqual(len({r["id"] for r in rows}), 24)
                for row in rows:
                    self.assertEqual(row["status"], "tertahan")
                    self.assertFalse(row["kode_bukti"])
                    self.assertFalse(row["sha256_apk"])

    def test_do_not_inherit_approvals_or_skip_gates(self):
        content = (ROOT / ".scratch/mobile-produksi/production-checklist.md").read_text()
        self.assertEqual(register(content), register(content.replace("- [ ]", "- [x]")))
        with self.assertRaises(ValueError):
            register(content.replace("- [ ]", "omitted", 1))
