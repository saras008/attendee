"""Run one disposable database per tier and stop on the first failed gate."""

import json
import subprocess
import sys
from concurrent.futures import FIRST_EXCEPTION, wait
from pathlib import Path
from threading import Event

ROOT = Path(__file__).resolve().parents[1]


def p95_seconds(samples):
    """Nearest rank. Round for display only, never before deciding the gate."""
    values = sorted(samples)
    return values[(95 * len(values) + 99) // 100 - 1]


def run_tiers(run=subprocess.run):
    # Hold one launcher revision throughout all tiers, even during local edits.
    launcher = (ROOT / "scripts/test-isolated.sh").read_text()
    for accounts in (50, 1000, 5000, 10000):
        args = ["--pilot-capacity"] if accounts == 50 else ["--scale-capacity", str(accounts)]
        print(f"Starting synthetic tier {accounts}", flush=True)
        result = run(
            ["bash", "-c", launcher, "scripts/test-isolated.sh", *args],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        if result.returncode or not qualified(result.stdout, accounts, http=False, report=True):
            print(f"Stopped at {accounts}. Do not increase load.", file=sys.stderr)
            return 1
    return 0


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Ambiguous measurement")
    return fields


def qualified(output, accounts, *, http, report=False):
    """A successful subprocess alone can mean pytest skipped the exercise."""
    if not output:
        return False
    rows = []
    for line in output.splitlines():
        if not line.startswith('{"registered":'):
            continue
        try:
            rows.append(json.loads(line, object_pairs_hook=_unique_fields))
        except (ValueError, RecursionError):
            return False
    if len(rows) != 1:
        return False
    row = rows[0]
    count = {50: 50, 1000: 300, 5000: 1500, 10000: 3000}[accounts]
    if not (
        row.get("registered") == accounts
        and row.get("people") == row.get("unique_received") == row.get("retries") == count
        and type(row.get("success_ratio")) in (int, float)
        and row.get("success_ratio") == 1
        and row.get("retry_schedule") == "inline"
    ):
        return False
    for field, limit in (("sync_p95_ms", 60000), ("drain_with_retries_s", 600)):
        value = row.get(field)
        if type(value) not in (int, float) or not 0 < value <= limit:
            return False
    if not http and not (
        type(row.get("not_started")) is int
        and row["not_started"] == 0
        and row.get("burst_pool", False) is None
        and row.get("concurrency") == 8
        and "workers" not in row
    ):
        return False
    if report:
        # Report only numeric aggregates, even across nested qualifications.
        print(
            f"{'HTTP' if http else 'Standard'} {accounts}: received={count}, retries={count}, "
            f"p95_ms={row['sync_p95_ms']}, drain_s={row['drain_with_retries_s']}",
            file=sys.stderr,
        )
    if not http:
        return True
    return (
        row.get("within_limits") is True
        and row.get("production_equivalent") is False
        and row.get("redis_counters") == count
        and isinstance(row.get("workers"), list)
        and len(row["workers"]) == 2
        and all(isinstance(w, dict) and w.get("requests") == count for w in row["workers"])
    )


def qualify_http(target, run=subprocess.run):
    """Re-run prerequisites each time. The 5000 launcher checks its own prerequisites."""
    stages = {
        5000: [
            ("--mobile-sync-http", 50),
            ("--scale-capacity", 1000),
            ("--mobile-sync-http", 1000),
        ],
        10000: [("--mobile-sync-http-through", 5000)],
    }[target]
    launcher = (ROOT / "scripts/test-isolated.sh").read_text()
    for option, accounts in stages:
        print(f"Checking {option} {accounts}", flush=True)
        result = run(
            ["bash", "-c", launcher, "scripts/test-isolated.sh", option, str(accounts)],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
        if result.returncode or not qualified(
            result.stdout, accounts, http=option != "--scale-capacity", report=True
        ):
            print(f"Blocked at {option} {accounts}. Do not increase load.", file=sys.stderr)
            return 1
    return 0


def schedule(pool, backlog, send, *, first_pass):
    """Run every duplicate check, optionally yielding sender slots to first attempts."""

    failed = Event()

    def guarded(fn, *args):
        # Workers can dequeue more jobs before the scheduling thread wakes up.
        # Stop sending immediately while allowing in-flight operations to finish.
        if failed.is_set():
            return None
        try:
            return fn(*args)
        except Exception:
            failed.set()
            raise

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

    entries = collect([pool.submit(guarded, submit, item) for item in backlog])
    if first_pass:
        collect([pool.submit(guarded, entry[1]) for entry in entries if entry is not None])
    return [entry[0] for entry in entries if entry is not None]


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--qualify-http" and sys.argv[2] in ("5000", "10000"):
        raise SystemExit(qualify_http(int(sys.argv[2])))
    if len(sys.argv) != 1:
        raise SystemExit("Invalid tier selection")
    raise SystemExit(run_tiers())
