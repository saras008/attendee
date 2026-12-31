"""Run with python -m scripts.pilot_metrics --demo."""

import argparse
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from app.services.pilot_metrics import Export, evaluate

DEMO_ORG = UUID(int=1)


def synthetic():
    end = datetime(2026, 12, 31, 12, tzinfo=UTC)
    now = end.isoformat()
    at = (end - timedelta(minutes=1)).isoformat()
    events, receipts = [], []
    for i in range(100):
        tx = str(UUID(int=i + 100))
        events.append(
            {"transaction": tx, "submitted": at, "outcome": "technical" if i == 99 else "sent"}
        )
        if i < 99:
            record = str(UUID(int=i + 200))
            receipts.append(
                {
                    "transaction": tx,
                    "assignment": str(UUID(int=i + 300)),
                    "action": "in",
                    "accepted": now,
                    "receipt": str(UUID(int=i + 400)),
                    "server_record": record,
                    "restored_record": record,
                    "evidence": "verified",
                }
            )
    events[0]["eligible_sync"] = at
    events.extend(events[0].copy() for _ in range(10))
    events.append({"transaction": str(UUID(int=500)), "submitted": at, "outcome": "business"})
    group = {
        "build": 10,
        "site": str(UUID(int=2)),
        "sessions": 201,
        "measured": 200,
        "crashed_sessions": 1,
        "active_devices": 10,
        "home_ms": [3000] * 19 + [4000],
        "submissions": events,
        "receipts": receipts,
        "reported": dict.fromkeys(
            ["diagnostics", "client", "server", "recovery", "critical", "incidents", "isolation"],
            now,
        ),
        "isolation_checks": ["read", "write", "download", "notification", "queue"],
        "unauthorized": 0,
        "incidents": [],
        "attendance_up": True,
        "storage_percent": 80.0,
        "certificate_near_expiry": False,
        "old_version": False,
    }
    return {
        "organization": str(DEMO_ORG),
        "start": (end - timedelta(hours=2)).isoformat(),
        "end": now,
        "cohorts": [group],
    }


def drill():
    data = synthetic()

    def run():
        return evaluate(Export.model_validate_json(json.dumps(data)), organization=DEMO_ORG)

    baseline = run()
    group = data["cohorts"][0]
    del group["reported"]["diagnostics"]
    outage = run()
    group["reported"]["diagnostics"] = data["end"]
    group["receipts"][0]["evidence"] = "missing"
    end = datetime.fromisoformat(data["end"])
    group["incidents"].append(
        {
            "severity": "SEV-1",
            "detected": (end - timedelta(minutes=20)).isoformat(),
            "responded": (end - timedelta(minutes=4)).isoformat(),
        }
    )
    return {"synthetic": True, "baseline": baseline, "outage": outage, "sev1": run()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--organization")
    parser.add_argument("file", type=Path, nargs="?")
    args = parser.parse_args()
    if args.demo and args.file is None and args.organization is None:
        result = drill()
    elif not args.demo and args.file and args.organization:
        try:
            result = evaluate(
                Export.model_validate_json(args.file.read_bytes()),
                organization=UUID(args.organization),
            )
        except (OSError, ValueError):
            parser.error("Berkas atau lingkup organisasi tidak valid.")
    else:
        parser.error("Gunakan --demo atau --organization UUID berkas.json")
    print(json.dumps(result, default=str, indent=2))
    return int(result.get("hold", False))


if __name__ == "__main__":
    raise SystemExit(main())
