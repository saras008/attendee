"""Recount the manual scorecard and check evidence links. No approval is issued."""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if sys.argv[1:] not in ([], ["--wave8"], ["--wave9"], ["--wave10"], ["--wave11"], ["--wave12"], ["--wave13"]):
    raise SystemExit("Use --wave8, --wave9, --wave10, --wave11, --wave12 or --wave13 for an updated scorecard")
wave = sys.argv[1][2:] if sys.argv[1:] else "wave7"
report = (ROOT / f"audit-{wave}.md").read_text()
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

if wave == "wave11":
    previous = (ROOT / "audit-wave10.md").read_text()
    partial = re.findall(r"^\| \[(\d\d) .*? \| P[012] \| 1 \|", previous, re.MULTILINE)
    matrix = (ROOT / "coding-wave11.md").read_text()
    covered = re.findall(r"^\| \[(\d\d)\]", matrix, re.MULTILINE)
    if len(partial) != 14 or covered != partial:
        raise ValueError("Matriks harus mencakup 14 tiket parsial gelombang 10 tepat sekali")
    for ticket, _, _, points in rows:
        expected = "1" if ticket in partial and ticket != "21" else "2"
        if points != expected:
            raise ValueError(f"Tinjau ulang perubahan poin tiket {ticket}")
