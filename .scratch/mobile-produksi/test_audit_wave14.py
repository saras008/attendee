import unittest
from pathlib import Path

from audit_wave14 import decisions, read_rows, report, scores, validate

HERE = Path(__file__).resolve().parent


class Review(unittest.TestCase):
    def setUp(self):
        self.rows = read_rows()
        self.checklist = (HERE / "production-checklist.md").read_text()
        self.progress = (HERE / "progress.md").read_text()

    def test_full_set_and_references(self):
        validate(self.rows, self.progress)
        self.assertEqual(len(self.rows), 39)
        self.assertEqual([r["id"] for r in self.rows if r["kode"] == "NA"], ["28"])

    def test_duplicate_missing_and_unlinked_evidence(self):
        for bad in (self.rows[:-1], self.rows[1:] + self.rows[-1:]):
            with self.assertRaises(ValueError):
                validate(bad, self.progress)
        for field, value in (("tes", "absent.py"), ("kode", "NA"), ("prioritas", "P9")):
            broken = [self.rows[0] | {field: value}, *self.rows[1:]]
            with self.assertRaises(ValueError):
                validate(broken, self.progress)

    def test_independent_scores(self):
        sample = [
            {"kode": "tersedia", "otomasi": "pendukung"},
            {"kode": "parsial", "otomasi": "langsung"},
            {"kode": "NA", "otomasi": "NA"},
        ]
        self.assertEqual(scores(sample), ["1/2 (50,0%)", "1/2 (50,0%)"])
        sample[0]["otomasi"] = "langsung"
        self.assertEqual(scores(sample), ["1/2 (50,0%)", "2/2 (100,0%)"])

    def test_decisions_do_not_count_repeated_rollout_checks(self):
        a, b = self.checklist.split("## C ·")
        edited = a + "## C ·" + b.replace("- [ ]", "- [x]")
        self.assertEqual(decisions(edited), decisions(self.checklist))
        with self.assertRaises(ValueError):
            decisions(a.replace("- [ ]", "- [other]", 1))
        initial = report(self.rows, self.checklist)
        self.assertNotEqual(initial, report(self.rows, a.replace("- [ ]", "- [x]", 1)))
