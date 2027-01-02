"""Offline kit tests. Real signature inspection runs separately on the synthetic pair."""

import csv
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from scripts.mobile_test_kit import DEMO, package
from scripts.mobile_uat import evaluate
from scripts.release_review import sha


class KitTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.output = self.folder / "kit.zip"
        self.api = "https://staging.attendance.internal/api/v1"
        self.args = {"api": "b" * 40, "mobile": "a" * 40, "endpoint": self.api, "pin": "3" * 64}
        self.meta = {
            "device_proofs": True,
            "environment": "staging",
            "build": 1234,
            "mobile_revision": self.args["mobile"],
            "certificate_sha256": self.args["pin"],
            "api_base_url_sha256": hashlib.sha256(self.api.encode()).hexdigest(),
            "sha256": {},
        }
        for filename in ("internal.apk", "upload.aab"):
            path = self.folder / filename
            path.write_bytes(filename.encode())
            self.meta["sha256"][filename] = sha(path)
        self.recheck = self.enterContext(patch("scripts.mobile_test_kit.subprocess.run"))

    def generate(self, **overrides):
        (self.folder / "verification.json").write_text(json.dumps(self.meta))
        package(self.folder, self.output, **(self.args | overrides))

    def test_blank_sheets_never_overwrite_evidence(self):
        self.generate()
        self.recheck.assert_called_once()
        with ZipFile(self.output) as archive:
            candidate = json.loads(archive.read("candidate.json"))
            self.assertEqual(candidate["decision"], "hold")
            self.assertEqual(candidate["candidate"], "staging:" + sha(self.folder / "internal.apk"))
            for name, count in (("uat.csv", 63), ("observasi.csv", 27)):
                rows = list(csv.DictReader(archive.read(name).decode("utf-8-sig").splitlines()))
                self.assertEqual(len(rows), count)
                self.assertTrue(all(not (row.get("result") or row.get("hasil")) for row in rows))
        with self.assertRaises(FileExistsError):
            self.generate()

    def test_ambiguous_pair_manifest_never_generates_a_kit(self):
        manifest = json.dumps(self.meta).replace(
            '"device_proofs": true', '"device_proofs": false, "device_proofs": true'
        )
        (self.folder / "verification.json").write_text(manifest)
        with self.assertRaisesRegex(ValueError, "Duplicate key"):
            package(self.folder, self.output, **self.args)
        self.recheck.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_all_kit_files_have_checksums(self):
        self.generate()
        with ZipFile(self.output) as archive:
            entries = archive.read("SHA256SUMS").decode().splitlines()
            self.assertEqual(len(entries), len(archive.namelist()) - 1)
            for line in entries:
                digest, name = line.split("  ")
                self.assertEqual(digest, hashlib.sha256(archive.read(name)).hexdigest())

    def test_demo_not_valid_uat(self):
        self.meta.update(
            mobile_revision=None, api_base_url_sha256=hashlib.sha256(DEMO.encode()).hexdigest()
        )
        self.generate(rehearsal=True, endpoint=None, pin=None)
        with ZipFile(self.output) as archive:
            candidate = json.loads(archive.read("candidate.json"))
        with self.assertRaises(ValueError):
            evaluate(candidate["candidate"], [])

    def test_mismatch(self):
        for changed in [
            {"pin": "0" * 64},
            {"mobile": "b" * 40},
            {"endpoint": DEMO},
            {"endpoint": self.api.replace("internal", "com")},
            {"rehearsal": True},
        ]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                self.generate(**changed)
        (self.folder / "upload.aab").write_bytes(b"invalid")
        with self.assertRaises(ValueError):
            self.generate()
        self.recheck.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_offline_schedule_and_device_guide(self):
        self.generate()
        with ZipFile(self.output) as archive:
            page = archive.read("MULAI.html").decode()
            self.assertIn("default-src 'none'", page)
            self.assertNotIn("](", archive.read("PERANGKAT.md").decode())
            self.assertEqual(
                archive.read("mobile_uat.py"), Path("scripts/mobile_uat.py").read_bytes()
            )
            data = json.loads(page.split("const data=", 1)[1].split(";\n", 1)[0])
            self.assertEqual(len(data["steps"]), 63)
            self.assertEqual(len({s["participant"] for s in data["steps"]}), 15)
            self.assertEqual(
                len({s["action"] for s in data["steps"] if s["task"].startswith("U")}), 12
            )
            self.assertTrue(all("](" not in s["expected"] for s in data["steps"]))

    def test_simulation_is_visibly_separate(self):
        self.meta.update(
            mobile_revision=None, api_base_url_sha256=hashlib.sha256(DEMO.encode()).hexdigest()
        )
        self.generate(rehearsal=True, endpoint=None, pin=None)
        with ZipFile(self.output) as archive:
            self.assertNotIn("mobile_uat.py", archive.namelist())
            self.assertIn(b'"candidate": "simulation:', archive.read("MULAI.html"))
            self.assertIn(b"SIMULASI", archive.read("PETUNJUK.txt"))

    def test_recheck_must_match_original_inputs(self):
        for filename in ("verification.json", "upload.aab", "internal.apk"):
            path = self.folder / filename
            original = path.read_bytes() if path.exists() else None
            self.recheck.side_effect = lambda *args, path=path, **kwargs: path.write_bytes(
                b"changed"
            )
            with self.subTest(filename=filename), self.assertRaises(ValueError):
                self.generate()
            self.assertFalse(self.output.exists())
            if original is not None:
                path.write_bytes(original)
