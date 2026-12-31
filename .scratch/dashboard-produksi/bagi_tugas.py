"""Generate the local work queue from tracker status and direct prerequisites."""

import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OWNERS = {
    "Attendance": {28, 29, 37, 55, 56, 57, 58, 59, 60, 64, 65, 66, 75, 83, 94, 95, 96},
    "Shifts": {30, 32, 33, 35, 38, 39, 40, 41, 42, 43, 44, 45, 46, 61, 62, 63, 70, 73, 80, 81, 86},
    "Signals": {
        31,
        36,
        47,
        48,
        49,
        50,
        51,
        52,
        53,
        54,
        67,
        68,
        76,
        77,
        78,
        79,
        82,
        87,
        90,
        91,
        92,
        98,
        99,
    },
    "Koordinator": {34, 69, 71, 72, 84, 85, 89, 100, 101, 102, 104, 105, 106, 107, 108, 109},
}
DONE = {"Audit selesai", "Lulus lokal"}


def read_tracker():
    issues = {}
    for line in (ROOT / "implementation-progress.md").read_text().splitlines():
        if not line.startswith("| ["):
            continue
        ticket, phase, priority, triage, status, _, _ = [v.strip() for v in line.split("|")[1:-1]]
        key, path = re.search(r"^\[(\d+) .*?\]\((issues/[^)]+)\)", ticket).groups()
        spec = (ROOT / path).read_text()
        if key in issues or f"Status: {triage}\n" not in spec:
            raise ValueError(f"Periksa tiket {key} dan pelacak")
        deps = re.findall(r"\[(\d+)\]", spec.split("Prasyarat:", 1)[1].splitlines()[0])
        issues[key] = (ticket, phase, priority, triage, status, deps)
    return issues


def queue():
    issues = read_tracker()
    if len(issues) != len(list((ROOT / "issues").glob("*.md"))):
        raise ValueError("Jumlah tiket dan pelacak berbeda")
    counts = Counter()
    rows = []
    for key, (ticket, phase, priority, triage, status, deps) in issues.items():
        if status in DONE:
            continue
        if any(dep not in issues or int(dep) >= int(key) for dep in deps):
            raise ValueError(f"Prasyarat tidak valid untuk {key}")
        pending = [dep for dep in deps if issues[dep][4] not in DONE]
        owners = [name for name, ids in OWNERS.items() if int(key) in ids]
        if triage == "ready-for-human":
            owners = ["Pemilik kewenangan"]
        if len(owners) != 1:
            raise ValueError(f"Periksa penanggung jawab {key}")
        owner = owners[0]
        counts[owner] += 1
        action = {
            "needs-triage": "Triage",
            "ready-for-agent": "Implementasi lokal",
            "ready-for-human": "Keputusan manusia",
            "needs-info": "Klarifikasi",
            "wontfix": "Tahan",
        }[triage]
        if pending:
            action = "Tunggu " + ", ".join(pending)
        rows.append(
            (
                owner,
                bool(pending),
                priority,
                int(phase),
                int(key),
                f"| {owner} | {ticket} | {phase} | {priority} | {action} |",
            )
        )
    header = [
        "# Antrean implementasi per agen",
        "",
        "[Aturan pembagian](pembagian-agen.md) · [Status dan bukti](implementation-progress.md) · [Peta dependensi](dependency-map.md)",
        "",
        f"{len(rows)} tiket terbuka. "
        + " · ".join(f"{k} {counts[k]}" for k in [*OWNERS, "Pemilik kewenangan"]),
        "",
        "Kolom langkah memeriksa prasyarat langsung. Triage belum berarti pekerjaan sudah dimulai. Persetujuan operasional dan rilis tetap mengikuti tiket masing-masing.",
        "",
        "| Penanggung jawab | Tiket | Fase | Prioritas | Langkah |",
        "|---|---|---|---|---|",
    ]
    return "\n".join(header + [row[-1] for row in sorted(rows)]) + "\n"


if __name__ == "__main__":
    (ROOT / "antrean-agen.md").write_text(queue())
