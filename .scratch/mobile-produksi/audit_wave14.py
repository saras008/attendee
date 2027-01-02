"""Recalculate a manually reviewed snapshot. Never authorize a deployment."""

import argparse
import csv
import hashlib
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
REPO = BASE.parents[1]
ROUTES = {
    "M": "Flutter",
    "B": "Build",
    "K": "Rollback",
    "U": "Unit",
    "D": "PostGIS",
    "C": "Startup",
    "P": "HTTP",
    "R": "Restore",
    "S": "Monitoring",
    "W": "Chromium",
    "N": "Inventaris",
}


def read_rows():
    with (BASE / "matrix-wave14.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def checked_file(base, relative):
    path = (base / relative).resolve()
    if not path.is_relative_to(REPO) or not path.is_file():
        raise ValueError(f"Rujukan tidak tersedia {relative}")


def validate(rows, progress):
    if [r["id"] for r in rows] != [f"{i:02}" for i in range(1, 40)]:
        raise ValueError("Periksa tiket hilang, ganda atau salah urut")
    for row in rows:
        number = row["id"]
        spec = row["spesifikasi"]
        if (
            not spec.startswith(f"issues/{number}-")
            or f"]({spec}) | {row['prioritas']} |" not in progress
            or row["prioritas"] not in {"P0", "P1", "P2"}
            or row["jalur"] not in ROUTES
            or None in row
            or not all(row.values())
        ):
            raise ValueError(f"Baris tidak lengkap atau tidak sesuai tiket {number}")
        if number == "28":
            if (row["kode"], row["otomasi"], row["jalur"], row["tes"]) != ("NA", "NA", "N", "-"):
                raise ValueError("Tiket 28 hanya inventaris")
        else:
            if (
                row["kode"] not in {"tersedia", "parsial", "kosong"}
                or row["otomasi"] not in {"langsung", "pendukung", "kosong"}
                or row["jalur"] == "N"
            ):
                raise ValueError(f"Klasifikasi tidak dikenal {number}")
            if row["otomasi"] != "kosong":
                checked_file(REPO, row["tes"])
        checked_file(BASE, spec)
        checked_file(BASE, row["bukti"])
        if row["kode"] != "kosong":
            checked_file(REPO, row["implementasi"])


def decisions(checklist):
    result = []
    for group, expected in (("A", 8), ("B", 4)):
        parts = checklist.split(f"## {group} ·")
        if len(parts) != 2:
            raise ValueError(f"Bagian {group} tidak unik")
        items = re.findall(r"^- \[([ xX])\]", parts[1].split("\n## ")[0], re.MULTILINE)
        if len(items) != expected:
            raise ValueError(f"Tinjau ulang checklist {group}")
        result.append(sum(x.lower() == "x" for x in items))
    return result


def fraction(done, total):
    return f"{done}/{total} ({done * 100 / total:.1f}%)".replace(".", ",")


def scores(rows):
    applicable = [r for r in rows if r["kode"] != "NA"]
    return [
        fraction(sum(r[field] == value for r in applicable), len(applicable))
        for field, value in (("kode", "tersedia"), ("otomasi", "langsung"))
    ]


def report(rows, checklist):
    pilot, rollout = decisions(checklist)
    code, tests = scores(rows)
    summary = [
        "# Audit gelombang 14 · 39 tiket mobile",
        "",
        "| Ukuran | Hasil | Dasar penghitungan |",
        "|---|---:|---|",
        f"| Coding | {code} | Implementasi utama tersedia di repositori |",
        f"| Pengujian otomatis langsung | {tests} | Sedikitnya satu perilaku utama diuji dan lulus pada gelombang ini |",
        f"| Kesiapan produksi yang disahkan | {fraction(pilot + rollout, 12)} | Pilot {pilot}/8 dan perluasan {rollout}/4 |",
        "",
        (
            "Bobot tiap tiket sama. Tiket 28 hanya meminta inventaris sehingga kedua ukuran teknis memakai 38 tiket. "
            "Untuk tiket keputusan dan pengukuran, coding dinilai dari alat yang diminta. "
            "Alat siap tidak membuktikan keputusan, kapasitas atau keberhasilan lapangan. "
            "Kode parsial tidak dihitung sebagai selesai. Tes pendukung hanya memeriksa sebagian alur, alat evaluasi "
            "atau simulasi keputusan. Tes langsung dapat memakai dependensi tiruan selama perilaku utama dijalankan. "
            "Persentase tes menunjukkan cakupan tiket, bukan cakupan baris atau rasio kasus hijau."
        ),
        "",
        (
            "Kesiapan dihitung terpisah dari [checklist A dan B](production-checklist.md). "
            "Bagian C dipakai berulang pada setiap tahap. [Audit lama](audit-wave13.md) memberi 0–2 poin "
            "untuk keluaran teknis dan bukti pengukuran. Angka 83,3% memakai definisi berbeda."
        ),
        "",
        (
            "Lihat [hasil eksekusi dan batas](regression-wave14.md), [matriks CSV](matrix-wave14.csv) "
            "dan [status resmi](progress.md). Tautan per baris menunjukkan satu contoh bukti. "
            "Penilaian dilakukan manual. Skrip memeriksa kelengkapan, rujukan dan aritmetika tanpa menjalankan ulang tes."
        ),
        "",
        "| Kelompok | Coding | Tes langsung |",
        "|---|---:|---:|",
    ]
    for priority in ("P0", "P1", "P2"):
        a, b = scores([r for r in rows if r["prioritas"] == priority])
        summary.append(f"| {priority} | {a} | {b} |")
    summary.extend(
        [
            "",
            "## Penilaian per tiket",
            "",
            "| Tiket | Kode | Tes otomatis | Bukti dan batas |",
            "|---|---|---|---|",
        ]
    )
    for r in rows:
        test = "—" if r["tes"] == "-" else f"[{r['otomasi']}](../../{r['tes']})"
        summary.append(
            f"| [{r['id']} {r['tiket']}]({r['spesifikasi']}) "
            f"| [{r['kode']}](../../{r['implementasi']}) | {test} "
            f"| [{ROUTES[r['jalur']]}]({r['bukti']}) · {r['catatan']} |"
        )
    return "\n".join(summary) + "\n"


def inventory(rows):
    # Fingerprint the reviewed files only. Unrelated edits and secret files are excluded.
    files = {
        BASE / "matrix-wave14.csv",
        BASE / "production-checklist.md",
        BASE / "regression-wave14.md",
        Path(__file__).resolve(),
    }
    for row in rows:
        files.update((BASE / row["spesifikasi"], BASE / row["bukti"]))
        for column in ("implementasi", "tes"):
            if row[column] != "-":
                files.add(REPO / row[column])
    return "".join(
        f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.relative_to(REPO)}\n"
        for path in sorted(files)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = read_rows()
    validate(rows, (BASE / "progress.md").read_text())
    output = report(rows, (BASE / "production-checklist.md").read_text())
    for link in re.findall(r"\]\(([^)]+)\)", output):
        checked_file(BASE, link)
    target = BASE / "audit-wave14.md"
    manifest = BASE / "evidence-wave14.sha256"
    contents = inventory(rows)
    if args.write:
        target.write_text(output)
        manifest.write_text(contents)
    elif not manifest.exists() or manifest.read_text() != contents:
        raise SystemExit("Berkas bukti berubah. Tinjau selisih sebelum memperbarui audit.")
    elif not target.exists() or target.read_text() != output:
        raise SystemExit("Audit berubah. Tinjau matriks dan checklist sebelum --write.")
    print("\n".join(output.splitlines()[4:7]))


if __name__ == "__main__":
    main()
