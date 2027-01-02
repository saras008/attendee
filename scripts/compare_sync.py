"""Run matching 1000/300 drills sequentially against fresh local PostGIS instances."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def snapshot(dest):
    for name in ("app", "tests", "migrations"):
        shutil.copytree(
            ROOT / name, dest / name, ignore=shutil.ignore_patterns(".env*", "__pycache__")
        )
    for pattern in (
        "scripts/*.py",
        "scripts/test-isolated.sh",
        "docker/cluster-check.py",
        "docker/receipt.sh",
        "docker/cluster-pgbouncer.sh",
        "docker-compose.yml",
        "docker-compose.prod.yml",
        "docker-compose.primary-tls.yml",
        "docker-compose.alert-relay.yml",
        ".github/workflows/ci.yml",
        "pyproject.toml",
        "docker/seaweedfs/render_s3_config.py",
        "docker/cluster-*.env.example",
        "docker-compose.cluster*.yml",
        "alembic.ini",
    ):
        for source in ROOT.glob(pattern):
            target = dest / source.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(source, target)
    digest = hashlib.sha256()
    for path in sorted(p for p in dest.rglob("*") if p.is_file()):
        digest.update(str(path.relative_to(dest)).encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def disposable_count():
    ids = subprocess.check_output(
        ["docker", "ps", "-q", "--filter", "ancestor=postgis/postgis:16-3.5"], text=True
    ).split()
    if not ids:
        return 0
    result = subprocess.run(
        [
            "docker",
            "inspect",
            "--format",
            '{{if and .HostConfig.AutoRemove (index .HostConfig.Tmpfs "/var/lib/postgresql/data")}}fixture{{end}}',
            *ids,
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        # A container may have disappeared between ps and inspect.
        return None
    return result.stdout.split().count("fixture")


def wait_for_idle(check=disposable_count, pause=time.sleep, attempts=180):
    clear = 0
    for _ in range(attempts):
        clear = clear + 1 if check() == 0 else 0
        if clear >= 3:
            return
        pause(5)
    raise RuntimeError("No quiet PostGIS window. No additional drill started.")


def assess(rows, *, standard_first=False):
    if len(rows) != 2:
        return "incomplete"
    for row, pooled in zip(rows, (not standard_first, standard_first), strict=True):
        data = row["observations"]
        if row["overlap"] or row["monitor_errors"]:
            return "inconclusive"
        if not (
            row["exit_code"] == 0
            and data["registered"] == 1000
            and data["concurrency"] == 8
            and data["people"] == data["unique_received"] == data["retries"] == 300
            and data["success_ratio"] == 1
            and data["not_started"] == 0
            and data["retry_schedule"] == "inline"
            and (data["burst_pool"] is not None) == pooled
            and data["sync_p95_ms"] is not None
            and 0 < data["sync_p95_ms"] <= 60000
            and 0 < data["drain_with_retries_s"] <= 600
        ):
            return "hold"
    return "local_pass"


def run_profile(work, pooled):
    wait_for_idle()
    args = ["bash", "scripts/test-isolated.sh", "--scale-capacity", "1000"]
    if pooled:
        args.append("--cluster-pool")
    print("Starting " + ("API pool" if pooled else "NullPool"), file=sys.stderr, flush=True)
    overlap = errors = samples = 0
    with tempfile.TemporaryFile(mode="w+") as log:
        with subprocess.Popen(
            args,
            cwd=work,
            env={**os.environ, "PYTHON": sys.executable},
            stdout=log,
            stderr=subprocess.STDOUT,
        ) as process:
            while process.poll() is None:
                count = disposable_count()
                samples += 1
                errors += count is None
                overlap += count is not None and count > 1
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        log.seek(0)
        results = [json.loads(line) for line in log if line.startswith('{"registered":')]
    if len(results) != 1:
        raise RuntimeError(
            "Missing or ambiguous capacity report. Run the isolated drill separately."
        )
    return {
        "observations": results[0],
        "exit_code": process.returncode,
        "samples": samples,
        "monitor_errors": errors,
        "overlap": overlap,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--standard-first", action="store_true", help="Run NullPool before the API pool"
    )
    standard_first = parser.parse_args().standard_first
    with tempfile.TemporaryDirectory(prefix="sync-comparison-") as directory:
        work = Path(directory)
        fingerprint = snapshot(work)
        rows = [run_profile(work, pooled) for pooled in (not standard_first, standard_first)]
        result = assess(rows, standard_first=standard_first)
        print(
            json.dumps(
                {
                    "source_sha256": fingerprint,
                    "production_equivalent": False,
                    "standard_first": standard_first,
                    "result": result,
                    "runs": rows,
                },
                indent=2,
            )
        )
        return 0 if result == "local_pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
