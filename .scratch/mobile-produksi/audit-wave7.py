"""Recount the manual scorecard and check evidence links. No approval is issued."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
report = (ROOT / "audit-wave7.md").read_text()
progress = (ROOT / "progress.md").read_text()
rows = re.findall(
    r"^\| \[(\d\d) [^\]]+\]\((issues/[^)]+)\) \| (P[012]) \| ([012]) \|", report, re.MULTILINE
)
if [int(r[0]) for r in rows] != list(range(1, 40)):
    raise ValueError("Periksa urutan dan jumlah tiket")
for ticket, path, priority, score in rows:
    if f"]({path}) | {priority} |" not in progress or not path.startswith(f"issues/{ticket}-"):
        raise ValueError(path)
for path in re.findall(r"\]\(([^)]+)\)", report):
    if not (ROOT / path).is_file():
        raise FileNotFoundError(path)
for level in ("P0", "P1", "P2", "Total"):
    values = [int(row[3]) for row in rows if level in (row[2], "Total")]
    print(level, sum(values), "/", 2 * len(values), f"{50 * sum(values) / len(values):.1f}%")
checklist = (ROOT / "production-checklist.md").read_text()
for group, count in (("A", 8), ("B", 4)):
    section = checklist.split(f"## {group} ·")[1].split("\n## ")[0]
    decisions = re.findall(r"^- \[([ xX])\]", section, re.MULTILINE)
    if len(decisions) != count:
        raise ValueError(f"Checklist {group} berubah. Tinjau ulang definisi.")
    print(group, sum(d.lower() == "x" for d in decisions), "/", count)
