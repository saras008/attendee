"""Run one disposable database per tier and stop on the first failed gate."""

import subprocess
import sys
from concurrent.futures import FIRST_EXCEPTION, wait
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run_tiers(run=subprocess.run):
    for accounts in (50, 1000, 5000, 10000):
        args = ["--pilot-capacity"] if accounts == 50 else ["--scale-capacity", str(accounts)]
        print(f"Starting synthetic tier {accounts}", flush=True)
        result = run(["bash", "scripts/test-isolated.sh", *args], cwd=ROOT, check=False)
        if result.returncode:
            print(f"Stopped at {accounts}. Do not increase load.", file=sys.stderr)
            return 1
    return 0


def schedule(pool, backlog, send, *, first_pass):
    """Run every duplicate check, optionally yielding sender slots to first attempts."""

    def submit(item):
        entry = send(item)
        if entry is not None and not first_pass:
            entry[1]()
        return entry

    def collect(tasks):
        done, waiting = wait(tasks, return_when=FIRST_EXCEPTION)
        if waiting:
            for task in waiting:
                task.cancel()
        for task in done:
            task.result()
        return [task.result() for task in tasks]

    entries = collect([pool.submit(submit, item) for item in backlog])
    if first_pass:
        collect([pool.submit(entry[1]) for entry in entries if entry is not None])
    return [entry[0] for entry in entries if entry is not None]


if __name__ == "__main__":
    raise SystemExit(run_tiers())
