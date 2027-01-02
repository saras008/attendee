"""Re-use the wave 14 rubric, keep the earlier evidence snapshot intact."""

import argparse
import csv
import hashlib
import re
from pathlib import Path

from audit_wave14 import BASE, REPO, checked_file, report, validate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    matrix = BASE / "matrix-wave15.csv"
    checklist = BASE / "production-checklist.md"
    with matrix.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))
    validate(rows, (BASE / "progress.md").read_text())
    output = (
        report(rows, checklist.read_text())
        .replace("gelombang 14 ·", "gelombang 15 ·")
        .replace("pada gelombang ini", "pada gelombang 14 atau 15")
        .replace("regression-wave14", "regression-wave15")
        .replace("matrix-wave14", "matrix-wave15")
    )
    for link in re.findall(r"\]\(([^)]+)\)", output):
        checked_file(BASE, link)
    paths = {
        matrix,
        checklist,
        Path(__file__).resolve(),
        BASE / "audit_wave14.py",
        BASE / "regression-wave15.md",
        BASE / "regression-wave14.md",
    }
    paths.update(
        REPO / path
        for path in (
            "scripts/mobile-regression.sh",
            "scripts/test-isolated.sh",
            "tests/test_mobile_sync_http.py",
            "scripts/release_review.py",
            "mobile/lib/main.dart",
            "mobile/tool/pilot_segments_test.dart",
            "tools/crash_staging/pubspec.yaml",
            ".scratch/mobile-produksi/perf-wave15.json",
            ".github/workflows/ci.yml",
            "scripts/pilot_rollout.py",
            "tests/test_rollout_input.py",
            "tests/test_pilot_rollout.py",
            "scripts/test_kit_browser.py",
            "mobile/tool/pilot_work_main.dart",
            "mobile/tool/pilot_vault.dart",
            "tools/crash_staging/pubspec.lock",
            "tests/test_device_replacements.py",
        )
    )
    for row in rows:
        paths.update(BASE / row[key] for key in ("spesifikasi", "bukti"))
        paths.update(REPO / row[key] for key in ("implementasi", "tes") if row[key] != "-")
    evidence = "".join(
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(REPO)}\n"
        for p in sorted(paths)
    )
    for name, content in (("audit-wave15.md", output), ("evidence-wave15.sha256", evidence)):
        path = BASE / name
        if args.write:
            path.write_text(content)
        elif not path.exists() or path.read_text() != content:
            raise SystemExit(f"Tinjau perubahan {name} sebelum memperbarui audit.")
    print("\n".join(output.splitlines()[4:7]))


if __name__ == "__main__":
    main()
