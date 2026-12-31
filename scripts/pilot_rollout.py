"""Local review only. Supply the trusted organization separately from the report."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from app.services.pilot_rollout import Expansion, Pilot, expansion, pilot


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ticket", choices=["04", "35"])
    parser.add_argument("file", type=Path, nargs="?")
    parser.add_argument("--organization", type=UUID)
    parser.add_argument("--schema", action="store_true")
    args = parser.parse_args()
    model, check = (Pilot, pilot) if args.ticket == "04" else (Expansion, expansion)
    if args.schema:
        print(json.dumps(model.model_json_schema(), indent=2))
        return 0
    if not args.file or not args.organization:
        parser.error("Supply --organization and a reviewed JSON file")
    try:
        result = check(model.model_validate_json(args.file.read_bytes()), args.organization)
    except (ValueError, PermissionError, OSError, OverflowError):
        result = {"decision": "hold", "blockers": ["missing_or_invalid_evidence"]}
    print(json.dumps(result, default=str, indent=2))
    return int(result["decision"] == "hold")


if __name__ == "__main__":
    raise SystemExit(main())
