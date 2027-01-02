"""Create blank, candidate-bound QA sheets after offline staging checks. Never publish."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from scripts.mobile_uat import DEVICES, FIELDS, ROLES, SCENARIOS, template
from scripts.release_review import require, require_staging_endpoint, sha, unique

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / ".scratch/mobile-produksi"
DEMO = "https://staging.example.test/api/v1"
OBSERVATIONS = [
    "skenario",
    "tiket",
    "tindakan",
    "hasil_wajib",
    "sha256_apk_staging",
    "versi_api",
    "model",
    "android",
    "ram_gb",
    "jaringan",
    "hemat_baterai",
    "waktu_iso8601",
    "hasil",
    "id_bukti",
    "catatan",
]


def sheet(headers, rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=headers)
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig")


def instructions(value):
    # A field kit must not depend on source-tree links or emulator scripts.
    return re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", value)


def tasks(candidate, api):
    required = set(SCENARIOS) | {f"R{i}" for i in range(1, 7)}
    rows = []
    for line in (DOCS / "test-matrix.md").read_text().splitlines():
        if not re.match(r"^\| [TR]\d", line):
            continue
        values = [cell.strip() for cell in line.split("|")[1:-1]]
        require(len(values) == 4 and values[0] in required, "Invalid field matrix")
        required.remove(values[0])
        rows.append(
            dict(zip(OBSERVATIONS[:6], [*map(instructions, values), candidate, api], strict=True))
        )
    require(not required, "Incomplete field matrix")
    return rows


def offline_form(report, matrix):
    actions = {r["skenario"]: (r["tindakan"], r["hasil_wajib"]) for r in matrix}
    routines = {}
    for line in (DOCS / "uat-33.md").read_text().splitlines():
        if not line.startswith("| "):
            continue
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) != 4 or not re.fullmatch("R[1-6]", cells[1]):
            continue
        role = cells[0].split("-")[0]
        require(
            role in ROLES
            and role not in routines
            and all(cells)
            and cells[1] == f"R{list(ROLES).index(role) + 1}",
            "Unexpected UAT role",
        )
        routines[role] = dict(zip(("U1", "U2"), cells[2:], strict=True))
    require(routines.keys() == ROLES.keys(), "Incomplete routine schedule")
    steps = []
    for item in template(report["candidate"]):
        participant, task = item["participant"], item["task"]
        if task.startswith("U"):
            action = routines[participant.split("-")[0]][task]
            expected = "Tujuan tercapai. Catat bantuan pada percobaan pertama."
        else:
            action, expected = actions[task]
        steps.append(
            {"participant": participant, "task": task, "action": action, "expected": expected}
        )
    payload = {
        "candidate": report["candidate"],
        "api": report["api_revision"],
        "build": report["build"],
        "steps": steps,
        "fields": FIELDS,
        "devices": sorted(DEVICES),
    }
    html = Path(__file__).with_name("uat_offline.html").read_text()
    return html.replace("__KIT__", json.dumps(payload).replace("<", r"\u003c"))


def package(folder, output, *, pin, endpoint, api, mobile, rehearsal=False):
    manifest = folder / "verification.json"
    original = manifest.read_bytes()
    meta = json.loads(original, object_pairs_hook=unique)
    if rehearsal:
        require(not pin and not endpoint and not meta["mobile_revision"], "Expected synthetic pair")
        pin, endpoint = meta["certificate_sha256"], DEMO
    else:
        require(pin and endpoint, "Supply independent staging pin and endpoint")
        require(
            meta["mobile_revision"] == mobile and re.fullmatch("[0-9a-f]{40}", mobile),
            "Unexpected mobile revision",
        )
        require_staging_endpoint(endpoint)
    require(
        re.fullmatch("[0-9a-f]{64}", pin) and pin == meta["certificate_sha256"], "Signer mismatch"
    )
    require(
        meta["api_base_url_sha256"] == hashlib.sha256(endpoint.encode()).hexdigest(),
        "Endpoint mismatch",
    )
    require(
        meta["environment"] == "staging" and meta["device_proofs"] is True,
        "Expected staging proofs",
    )
    hashes = {name: sha(folder / name) for name in ("internal.apk", "upload.aab")}
    require(meta["sha256"] == hashes, "Changed release pair")
    subprocess.run(
        [sys.executable, "scripts/release_pair.py", "recheck", folder.resolve(), pin],
        cwd=ROOT / "mobile",
        check=True,
    )
    require(
        original == manifest.read_bytes()
        and all(sha(folder / name) == digest for name, digest in hashes.items()),
        "Release pair changed during verification",
    )
    digest = hashes["internal.apk"]
    candidate = ("simulation:" if rehearsal else "staging:") + digest
    report = {
        "candidate": candidate,
        "build": meta["build"],
        "artifacts": hashes,
        "mode": "simulation" if rehearsal else "staging",
        "decision": "hold",
        "api_revision": api,
        "mobile_revision": meta["mobile_revision"],
    }
    fields = tasks(candidate if rehearsal else digest, api)
    files = {
        "MULAI.html": offline_form(report, fields),
        "PERANGKAT.md": (
            "# SIMULASI · Jangan memasang aplikasi atau menjalankan uji lapangan.\n\n"
            if rehearsal
            else ""
        )
        + instructions((DOCS / "physical-checklist.md").read_text()),
        "candidate.json": json.dumps(report, indent=2),
        "observasi.csv": sheet(OBSERVATIONS, fields),
        "uat.csv": sheet(FIELDS, template(candidate)),
        "PETUNJUK.txt": (
            "SIMULASI. Dilarang memasang, login, atau memakai hasil ini untuk UAT.\n"
            if rehearsal
            else "Staging. Periksa kembali host, hash, versi API dan akses sebelum pemasangan.\n"
        )
        + "Ekstrak arsip dan buka MULAI.html di browser. Tidak perlu server atau koneksi.\n"
        "Koordinator mengisi satu draf induk. Gunakan tombol Unduh draf sebelum keluar.\n"
        "Buka draf pada halaman kosong untuk melanjutkan. Jangan gabungkan dua kandidat.\n"
        "CSV lengkap tersedia setelah 63 tugas tercatat. Simpan semua percobaan ulang.\n"
        "Gunakan PERANGKAT.md dan salin observasi.csv per perangkat.\n"
        "Tahan rilis. Hasil masih kosong. Gunakan hanya akun dan bukti sintetis.\n"
        "Catat observasi per perangkat. Masukkan hasil resmi secara terpisah ke uat.csv.\n"
        "Dilarang menyertakan identitas, foto, koordinat, token atau kata sandi.\n",
    }
    if not rehearsal:
        files["mobile_uat.py"] = Path(__file__).with_name("mobile_uat.py").read_bytes()
        files["PETUNJUK.txt"] += (
            "Periksa CSV lengkap dengan Python 3.11+ dari folder hasil ekstraksi.\n"
            f"python3 mobile_uat.py check {candidate} staging-uat.csv\n"
            "Kode 0 memenuhi angka UAT, 1 belum memenuhi, 2 masukan tidak valid. "
            "QA dan HR tetap harus memeriksa bukti sebelum keputusan rilis.\n"
        )
    files["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()}  {name}\n"
        for name, value in sorted(files.items())
    )
    with ZipFile(output, "x") as archive:
        for name, content in files.items():
            archive.writestr(name, content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pair", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--pin")
    parser.add_argument("--endpoint")
    parser.add_argument("--rehearsal", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    subprocess.run(["bash", "scripts/mobile-regression.sh", "checks"], cwd=ROOT, check=True)

    def git(*command):
        return subprocess.check_output(["git", *command], cwd=ROOT, text=True).strip()

    if not args.rehearsal:
        require(not git("status", "--porcelain", "--ignore-submodules=none"), "Dirty checkout")
        require(
            git("-C", "mobile", "rev-parse", "HEAD") == git("rev-parse", "HEAD:mobile"),
            "Unexpected checkout",
        )
    package(
        args.pair,
        args.output,
        pin=args.pin,
        endpoint=args.endpoint,
        api=git("rev-parse", "HEAD") if not args.rehearsal else "simulation",
        mobile=git("rev-parse", "HEAD:mobile"),
        rehearsal=args.rehearsal,
    )


if __name__ == "__main__":
    try:
        main()
    except (ValueError, TypeError, KeyError, OSError, subprocess.CalledProcessError):
        raise SystemExit(
            "Cannot create test kit. Check staging, output path, revision and pair."
        ) from None
