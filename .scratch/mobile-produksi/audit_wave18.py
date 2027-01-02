"""Recheck local release inputs without connecting to a deployment or issuing approval."""

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from audit_wave14 import BASE, REPO, decisions, scores, validate

sys.path.insert(0, str(REPO))
from scripts import compare_sync, scale_mobile
from scripts.release_review import unique


def git(*args):
    return subprocess.check_output(["git", *args], cwd=REPO, text=True).strip()


def check_measurements(data, *, standard_first=True):
    if data["production_equivalent"] is not False or data["standard_first"] is not standard_first:
        raise ValueError("Unexpected order or environment")
    runs = data["runs"]
    if len(runs) != 2 or data["result"] != compare_sync.assess(runs, standard_first=standard_first):
        raise ValueError("Incomplete or inconsistent comparison")
    standard, pool = runs if standard_first else reversed(runs)
    if (
        standard["observations"]["burst_pool"] is not None
        or pool["observations"]["burst_pool"] is None
    ):
        raise ValueError("Unexpected profile")
    if any(r["samples"] <= 0 or r["overlap"] or r["monitor_errors"] for r in runs):
        return False
    check = scale_mobile.qualified(
        json.dumps(standard["observations"], sort_keys=False), 1000, http=False
    )
    return (
        check
        and standard["exit_code"] == 0
        and standard["samples"] > 0
        and standard["overlap"] == 0
        and standard["monitor_errors"] == 0
    )


def main():
    with (BASE / "matrix-wave18.csv").open(newline="") as stream:
        rows = list(csv.DictReader(stream))
    validate(rows, (BASE / "progress.md").read_text())
    data = json.loads((BASE / "perf-wave18.json").read_bytes(), object_pairs_hook=unique)
    reverse = json.loads((BASE / "perf-wave18-reverse.json").read_bytes(), object_pairs_hook=unique)
    if data["source_sha256"] != reverse["source_sha256"]:
        raise ValueError("Comparison sources differ")
    standard = check_measurements(data)
    repeated = check_measurements(reverse, standard_first=False)
    with TemporaryDirectory() as work:
        matching = compare_sync.snapshot(Path(work)) == data["source_sha256"]
    pilot = subprocess.run(
        [
            sys.executable,
            "-m",
            "scripts.pilot_readiness",
            "check",
            str(BASE / "pilot-register-34.json"),
        ],
        cwd=REPO,
        capture_output=True,
        check=False,
    )
    if pilot.returncode not in (0, 1) or not pilot.stdout:
        raise ValueError("Cannot read pilot register")
    status = json.loads(pilot.stdout, object_pairs_hook=unique)
    archives = REPO / "dist/mobile/wave17"
    hashes = {}
    for line in (BASE / "handoff-wave17.md").read_text().splitlines():
        digest, _, name = line.partition("  ")
        if name in {"deployment.zip", "latihan-uat.zip"}:
            hashes[name] = hashlib.sha256((archives / name).read_bytes()).hexdigest() == digest
    print(
        json.dumps(
            {
                "technical_scores": scores(rows),
                "approved_groups_pilot_and_expansion": decisions(
                    (BASE / "production-checklist.md").read_text()
                ),
                "standard_1000_observed_pass": [standard, repeated],
                "local_comparison": [data["result"], reverse["result"]],
                "benchmark_source_unchanged": matching,
                "checkout_clean": not git("status", "--porcelain", "--ignore-submodules=none"),
                "mobile_matches_gitlink": git("rev-parse", "HEAD:mobile")
                == git("-C", "mobile", "rev-parse", "HEAD"),
                "handoff_archives_match": len(hashes) == 2 and all(hashes.values()),
                "register_only": status["decision"],
                "register_only_blocker_count": len(status["blockers"]),
                "authorizes_release": False,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
