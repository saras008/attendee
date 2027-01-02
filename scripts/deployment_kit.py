"""Create a documentation-only, offline deployment handoff. Never start services."""

import argparse
import csv
import hashlib
import io
import re
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
GUIDES = (
    "PRODUCTION_DEPLOYMENT.md",
    "production-replica.md",
    "PRODUCTION_HARDENING.md",
    "BACKUP_RESTORE_RUNBOOK.md",
    "CLUSTER_DEPLOYMENT.md",
    "mobile-receipts.md",
)
FIELDS = (
    "id",
    "syarat",
    "revisi_api",
    "sha256_apk",
    "status",
    "fungsi",
    "waktu_iso8601",
    "kode_bukti",
)


def register(checklist):
    """Leave all evidence empty even if the source checklist changes state."""
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(FIELDS)
    for group, expected in (("A", 8), ("B", 4), ("C", 3)):
        parts = checklist.split(f"## {group} ·")
        if len(parts) != 2:
            raise ValueError("Missing or duplicate checklist section")
        section = parts[1].split("\n## ")[0]
        items = re.findall(r"^- \[[ xX]\] (.+)$", section, re.MULTILINE)
        if len(items) != expected:
            raise ValueError("Review checklist before generating a new kit")
        for stage in ("5", "20", "50", "100") if group == "C" else ("",):
            for index, text in enumerate(items, 1):
                key = f"{group}{index}" + (f"-{stage}%" if stage else "")
                writer.writerow([key, text, "", "", "tertahan", "", "", ""])
    return output.getvalue().encode("utf-8-sig")


def package(target):
    base = ROOT / ".scratch/mobile-produksi"
    checklist = (base / "production-checklist.md").read_text()
    checklist = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", checklist)
    files = {
        "MULAI.md": (base / "deployment-handoff.md").read_bytes(),
        "keputusan.csv": register(checklist),
        "checklist.md": re.sub(r"^- \[[xX]\]", "- [ ]", checklist, flags=re.MULTILINE).encode(),
    }
    for name in GUIDES:
        files[name] = (ROOT / "docs" / name).read_bytes()
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in sorted(files.items())
    ).encode()
    with ZipFile(target, "x") as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    package(parser.parse_args().target)
