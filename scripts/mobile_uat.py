"""Collect staging results without credentials, device identifiers or free text."""

import argparse
import csv
import json
import re
from pathlib import Path

ROLES = {"Security": 3, "Cleaning": 3, "Driver": 2, "Staff": 2, "Supervisor": 2, "HR": 2}
DEVICES = {"android7-2to3", "entry-3", "mid-4to6", "high-8plus", "aggressive"}
SCENARIOS = [f"T{i:02}" for i in range(1, 21)] + ["T11a"]
FIELDS = [
    "candidate",
    "participant",
    "task",
    "attempt",
    "device",
    "seconds",
    "result",
    "help",
    "blocker",
    "evidence",
]


def schedule():
    for task in SCENARIOS:
        yield "QA", task
    for number, (role, count) in enumerate(ROLES.items(), 1):
        for index in range(1, count + 1):
            participant = f"{role}-{index}"
            for task in (f"R{number}", "U1", "U2"):
                yield participant, task


def template(candidate):
    return [
        dict.fromkeys(FIELDS, "")
        | {"candidate": candidate, "participant": person, "task": task, "attempt": "1"}
        for person, task in schedule()
    ]


def evaluate(candidate, rows):
    if not re.fullmatch(r"staging:[0-9a-f]{64}", candidate):
        raise ValueError("Gunakan staging: diikuti SHA-256 kandidat.")
    required = set(schedule())
    attempts = {}
    evidence = set()
    devices = set()
    for line, row in enumerate(rows, 2):

        def reject(line=line):
            raise ValueError(f"Baris {line} tidak valid atau duplikat.")

        if set(row) != set(FIELDS) or not all(row.values()) or row["candidate"] != candidate:
            reject()
        person, task = row["participant"], row["task"]
        key = (person, task)
        if key not in required or not re.fullmatch("[1-9][0-9]{0,2}", row["attempt"]):
            reject()
        attempt = int(row["attempt"])
        records = attempts.setdefault(key, {})
        if (
            attempt in records
            or row["evidence"] in evidence
            or not re.fullmatch("EV-[0-9]{4,9}", row["evidence"])
        ):
            reject()
        if not re.fullmatch("[1-9][0-9]{0,6}", row["seconds"]) or row["result"] not in {
            "pass",
            "fail",
        }:
            reject()
        if row["help"] not in {"yes", "no"} or row["blocker"] not in {"yes", "no"}:
            reject()
        if row["device"] not in DEVICES and not (
            row["device"] == "web"
            and (person.startswith("HR-") or person == "QA" and task in {"T03", "T18", "T20"})
        ):
            reject()
        if person != "QA" and task.startswith("R") and attempt == 1:
            devices.add(row["device"])
        records[attempt] = row
        evidence.add(row["evidence"])
    if set(attempts) != required:
        raise ValueError(f"Jadwal tidak lengkap, kurang {len(required - set(attempts))} baris.")
    for records in attempts.values():
        if len(records) != max(records):
            raise ValueError("Nomor percobaan terputus.")
    routine = [r[1] for (_, task), r in attempts.items() if task.startswith("U")]
    independent = sum(r["result"] == "pass" and r["help"] == "no" for r in routine)
    failed = [
        f"{p}/{t}"
        for (p, t), r in attempts.items()
        if not t.startswith("U") and any(x["result"] != "pass" for x in r.values())
    ]
    blocked = [r["evidence"] for r in rows if r["blocker"] == "yes"]
    repeats = [r["evidence"] for r in rows if r["attempt"] != "1"]
    missing = sorted(DEVICES - devices)
    return {
        "criteria_met": not (failed or blocked or missing)
        and independent * 100 >= 95 * len(routine),
        "routine_independent": independent,
        "routine_scheduled": len(routine),
        "routine_percent": round(100 * independent / len(routine), 2),
        "critical_failed": failed,
        "blockers": blocked,
        "missing_device_profiles": missing,
        "repeat_evidence": repeats,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["init", "check"])
    parser.add_argument("candidate")
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    if not re.fullmatch(r"staging:[0-9a-f]{64}", args.candidate):
        parser.error("Gunakan staging: diikuti SHA-256 kandidat.")
    try:
        if args.action == "init":
            with args.file.open("x", newline="", encoding="utf-8") as out:
                writer = csv.DictWriter(out, fieldnames=FIELDS)
                writer.writeheader()
                writer.writerows(template(args.candidate))
            return
        with args.file.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            if reader.fieldnames != FIELDS:
                raise ValueError("Kolom tidak sesuai templat.")
            report = evaluate(args.candidate, list(reader))
    except (ValueError, OSError, csv.Error) as error:
        parser.error(str(error))
    print(json.dumps({"candidate": args.candidate, **report}, indent=2))
    if not report["criteria_met"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
