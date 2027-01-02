"""Compare a staged Android queue and Dart counters against a trusted server sample."""

import argparse
import json
from pathlib import Path
from uuid import UUID

from pydantic import AwareDatetime, NonNegativeInt, PositiveInt

from app.services.pilot_metrics import Export, Record, Submission, evaluate


class DartCounters(Record):
    sessions: NonNegativeInt
    measured: NonNegativeInt
    crashed_sessions: NonNegativeInt


class StagingSample(Record):
    organization: UUID
    site: UUID
    build: PositiveInt
    start: AwareDatetime
    end: AwareDatetime
    client_at: AwareDatetime
    diagnostics_at: AwareDatetime
    diagnostics: DartCounters
    submissions: list[Submission]


def compare(server: Export, sample: StagingSample, organization: UUID):
    """One controlled window per file. Never issue a deployment decision."""
    if (
        sample.organization != organization
        or server.organization != organization
        or server.start != sample.start
        or server.end != sample.end
        or len(server.cohorts) != 1
    ):
        raise ValueError("scope mismatch")
    group = server.cohorts[0]
    if (
        group.site != sample.site
        or group.build != sample.build
        or group.submissions
        or group.sessions
        or {"client", "diagnostics"}.intersection(group.reported)
    ):
        raise ValueError("ambiguous source")
    if len({row.transaction for row in sample.submissions}) != len(sample.submissions):
        raise ValueError("only one queue snapshot per transaction")
    for row in sample.submissions:
        if row.submitted > sample.client_at or (
            row.eligible_sync and row.eligible_sync > sample.client_at
        ):
            raise ValueError("invalid observation time")
    data = server.model_dump()
    cohort = data["cohorts"][0]
    cohort.update(sample.diagnostics.model_dump(), submissions=sample.submissions)
    cohort["reported"].update(client=sample.client_at, diagnostics=sample.diagnostics_at)
    report = evaluate(Export.model_validate(data), organization=organization)
    return {
        "mode": "staging_snapshot",
        "hold": True,
        "limitations": ["dart_only", "queue_only", "retry_history_unavailable"],
        "measurements": report["overall"] | {"retries": None},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--organization", required=True)
    parser.add_argument("server", type=Path)
    parser.add_argument("sample", type=Path)
    args = parser.parse_args()
    try:
        report = compare(
            Export.model_validate_json(args.server.read_bytes()),
            StagingSample.model_validate_json(args.sample.read_bytes()),
            UUID(args.organization),
        )
    except (ValueError, OSError):
        parser.error("Berkas atau cakupan sampel tidak valid.")
    print(json.dumps(report, default=str, indent=2))
    return int(report["hold"])


if __name__ == "__main__":
    raise SystemExit(main())
