"""Local staging receiver. Caller must authenticate the source and approve its namespace."""

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from app.services.pilot_receive import receive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--organization", type=UUID, required=True)
    parser.add_argument("--namespace", type=UUID, required=True)
    args = parser.parse_args()
    if os.environ.get("APP_ENV") not in {"staging", "test"}:
        parser.error("Only isolated staging or test supported")
    try:
        receipt = receive(
            args.source, args.organization, args.namespace, sys.stdin.buffer, datetime.now(UTC)
        )
    except (ValueError, OSError, RecursionError):
        parser.error("Window not accepted. Check plan, time, permissions and retry contents.")
    print(receipt)


if __name__ == "__main__":
    main()
