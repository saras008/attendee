"""Offline evaluator for a trusted, single-tenant export. Never accepts mobile raw logs."""

from collections import Counter, defaultdict
from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, NonNegativeInt, model_validator

Milliseconds = NonNegativeInt
Severity = Literal["SEV-1", "SEV-2", "SEV-3", "SEV-4"]
ISOLATION = {"read", "write", "download", "notification", "queue"}
RESPONSE = {
    "SEV-1": ("15 menit", "Piket teknis dan keamanan"),
    "SEV-2": ("1 jam", "Piket teknis dan operasional"),
    "SEV-3": ("1 hari kerja", "Tim produk"),
    "SEV-4": ("3 hari kerja", "Dukungan"),
}


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Submission(Record):
    transaction: UUID
    submitted: AwareDatetime
    outcome: Literal["sent", "pending", "technical", "timeout", "business"]
    eligible_sync: AwareDatetime | None = None


class Receipt(Record):
    transaction: UUID
    assignment: UUID
    action: Literal["in", "out"]
    accepted: AwareDatetime
    # Same stable receipt on retries. A distinct receipt is a second server write.
    receipt: UUID
    server_record: UUID
    restored_record: UUID | None
    evidence: Literal["verified", "missing", "not_required", "unknown"]


class Incident(Record):
    severity: Severity
    detected: AwareDatetime
    responded: AwareDatetime | None = None
    closed: AwareDatetime | None = None
    # Use the approved business calendar for SEV-3 and SEV-4.
    workday_due: AwareDatetime | None = None

    def response(self, end):
        if self.severity in ("SEV-1", "SEV-2"):
            due = self.detected + timedelta(minutes=15 if self.severity == "SEV-1" else 60)
        else:
            due = self.workday_due
        if due is None or due <= self.detected or self.detected > end:
            raise ValueError("invalid incident deadline")
        if self.responded and not self.detected <= self.responded <= end:
            raise ValueError("invalid response")
        if self.closed and (not self.responded or not self.responded <= self.closed <= end):
            raise ValueError("invalid closure")
        target, owner = RESPONSE[self.severity]
        return {
            "severity": self.severity,
            "owner": owner,
            "target": target,
            "detected": self.detected,
            "deadline": due,
            "responded": self.responded,
            "open": self.closed is None,
            "escalate": self.responded > due if self.responded else end >= due,
        }


class Cohort(Record):
    build: Annotated[int, Field(gt=0)]
    site: UUID
    # Only aggregate counts. No crash/session ID may be joined to a submission.
    sessions: NonNegativeInt
    measured: NonNegativeInt
    crashed_sessions: NonNegativeInt
    active_devices: NonNegativeInt
    home_ms: list[Milliseconds]
    submissions: list[Submission]
    receipts: list[Receipt]
    reported: dict[
        Literal[
            "diagnostics", "client", "server", "recovery", "critical", "incidents", "isolation"
        ],
        AwareDatetime,
    ]
    isolation_checks: list[Literal["read", "write", "download", "notification", "queue"]]
    unauthorized: NonNegativeInt
    incidents: list[Incident]
    attendance_up: bool
    storage_percent: Annotated[float, Field(ge=0, le=100)]
    certificate_near_expiry: bool
    old_version: bool

    @model_validator(mode="after")
    def check_sessions(self):
        if not self.crashed_sessions <= self.measured <= self.sessions:
            raise ValueError("inconsistent session totals")
        return self


class Export(Record):
    organization: UUID
    start: AwareDatetime
    end: AwareDatetime
    cohorts: list[Cohort]

    @model_validator(mode="after")
    def check_scope(self):
        if self.end <= self.start:
            raise ValueError("invalid interval")
        seen = set()
        owners = {}
        for c in self.cohorts:
            key = (c.build, c.site)
            if key in seen:
                raise ValueError("duplicate cohort")
            seen.add(key)
            for at in c.reported.values():
                if not self.start <= at <= self.end:
                    raise ValueError("outside reporting interval")
            for event in [*c.submissions, *c.receipts]:
                at = event.accepted if isinstance(event, Receipt) else event.submitted
                if not self.start <= at <= self.end:
                    raise ValueError("outside reporting interval")
                if owners.setdefault(event.transaction, key) != key:
                    raise ValueError("ambiguous transaction scope")
        return self


def p95(values):
    return sorted(values)[(95 * len(values) - 1) // 100] if values else None


def ratio(n, d):
    return {"count": n, "total": d, "percent": 100 * n / d if d else None}


def _measure(groups, end):
    submissions = defaultdict(list)
    receipts = {}
    assignments = {}
    records = {}
    receipt_ids = {}
    duplicates = set()
    problems = set()
    flags = set()
    stale = set()
    incidents = []
    home = []
    for c in groups:
        for key in (
            "diagnostics",
            "client",
            "server",
            "recovery",
            "critical",
            "incidents",
            "isolation",
        ):
            last = c.reported.get(key)
            if last is None or (end - last).total_seconds() > (30 if key == "critical" else 300):
                stale.add(key)
        if (
            not c.measured
            or not c.home_ms
            or not c.submissions
            or set(c.isolation_checks) != ISOLATION
        ):
            problems.add("incomplete_sample")
        if not c.attendance_up:
            flags.add(("critical", "attendance_down"))
        if c.unauthorized:
            flags.add(("critical", "tenant_access"))
        if c.storage_percent > 80:
            flags.add(("high", "storage"))
        if c.certificate_near_expiry:
            flags.add(("high", "certificate"))
        if c.old_version:
            flags.add(("info", "old_version"))
        incidents.extend(i.response(end) for i in c.incidents)
        home.extend(c.home_ms)
        for event in c.submissions:
            submissions[event.transaction].append(event)
        for r in c.receipts:
            tx = r.transaction
            if r.evidence == "missing":
                flags.add(("critical", "evidence_lost"))
            if r.evidence == "unknown":
                problems.add("unverified_evidence")
            if r.restored_record != r.server_record:
                flags.add(("critical", "recovery_mismatch"))
            prior = receipts.setdefault(tx, r)
            if prior.receipt != r.receipt or prior.server_record != r.server_record:
                duplicates.add(tx)
            elif prior != r:
                problems.add("inconsistent_receipt")
            # Checkout updates the same attendance record as check-in.
            # A record cannot be reused by a different assignment.
            scope = (r.assignment, c.site)
            if records.setdefault(r.server_record, scope) != scope:
                duplicates.add(tx)
            for seen, key in (
                (assignments, (r.assignment, r.action)),
                (receipt_ids, r.receipt),
            ):
                if seen.setdefault(key, tx) != tx:
                    duplicates.add(tx)
    if duplicates:
        flags.add(("critical", "duplicate_transaction"))
    if receipts.keys() - submissions.keys():
        problems.add("orphan_receipt")
    rejected = accepted = recent = failures = pending = sync_failed = timeouts = 0
    sync = []
    for tx, attempts in submissions.items():
        first = min(a.submitted for a in attempts)
        last = max(a.submitted for a in attempts)
        outcomes = {a.outcome for a in attempts}
        receipt = receipts.get(tx)
        if "business" in outcomes:
            rejected += 1
            if receipt or "sent" in outcomes:
                problems.add("conflicting_rejection")
            continue
        if "sent" in outcomes and not receipt:
            problems.add("missing_receipt")
        technical = bool(
            {a.outcome for a in attempts if a.submitted == last} & {"technical", "timeout"}
        )
        if receipt:
            accepted += 1
            if receipt.accepted < first:
                problems.add("invalid_receipt_time")
        else:
            pending += 1
            if end - first > timedelta(hours=1):
                flags.add(("high", "queue_age"))
        if end - first < timedelta(minutes=10):
            recent += 1
            failures += int(not receipt and technical)
        times = [a.eligible_sync for a in attempts if a.eligible_sync is not None]
        if times:
            start = min(times)
            if start < first or start > end or (receipt and start > receipt.accepted):
                problems.add("invalid_sync_window")
            elif receipt:
                sync.append((receipt.accepted - start) / timedelta(milliseconds=1))
            else:
                sync_failed += 1
                timeouts += int("timeout" in outcomes)
    if recent >= 20 and failures * 100 > 5 * recent:
        flags.add(("critical", "technical_failures"))
    if stale:
        problems.add("source_unavailable")
    if sync_failed:
        problems.add("sync_unconfirmed")
    measured = sum(c.measured for c in groups)
    sessions = sum(c.sessions for c in groups)
    healthy = measured - sum(c.crashed_sessions for c in groups)
    valid = len(submissions) - rejected
    if not valid or not sync or not groups:
        problems.add("incomplete_sample")
    if any(i["open"] and i["severity"] in ("SEV-1", "SEV-2") for i in incidents):
        problems.add("severe_incident")
    if healthy * 1000 < 995 * measured:
        problems.add("crash_free")
    if accepted * 100 < 99 * valid:
        problems.add("delivery")
    home95, sync95 = p95(home), p95(sync)
    if home95 is not None and home95 > 3000:
        problems.add("home_latency")
    if sync95 is not None and sync95 > 60000:
        problems.add("sync_latency")
    if any(priority == "critical" for priority, _ in flags):
        problems.add("critical_alert")
    return {
        "status": "hold" if problems else "targets_met",
        "reasons": sorted(problems),
        "stale_sources": sorted(stale),
        "coverage": ratio(measured, sessions),
        "crash_free": ratio(healthy, measured),
        "delivery": ratio(accepted, valid),
        "business_rejections": rejected,
        "retries": sum(len(a) - 1 for a in submissions.values()),
        "pending": pending,
        "technical_10m": ratio(failures, recent),
        "duplicates": len(duplicates),
        "missing_evidence": sum(r.evidence == "missing" for r in receipts.values()),
        "recovery_mismatches": sum(r.server_record != r.restored_record for r in receipts.values()),
        "unauthorized": sum(c.unauthorized for c in groups),
        "home": {"samples": len(home), "p95_ms": home95},
        "sync": {
            "samples": len(sync),
            "p95_ms": sync95,
            "failed": sync_failed,
            "timeouts": timeouts,
        },
        "alerts": [{"priority": priority, "reason": reason} for priority, reason in sorted(flags)],
        "incidents": incidents,
    }


def evaluate(batch: Export, *, organization: UUID):
    if batch.organization != organization:
        raise PermissionError("wrong organization")
    total = _measure(batch.cohorts, batch.end)
    devices = sum(c.active_devices for c in batch.cohorts)
    builds = Counter()
    by_build = defaultdict(list)
    by_site = defaultdict(list)
    details = []
    for c in batch.cohorts:
        builds[c.build] += c.active_devices
        by_build[c.build].append(c)
        by_site[str(c.site)].append(c)
        details.append(
            {
                "site": str(c.site),
                "build": c.build,
                "reported": c.reported,
                "active_devices": c.active_devices,
                **_measure([c], batch.end),
            }
        )
    build_reports = {k: _measure(v, batch.end) for k, v in by_build.items()}
    site_reports = {k: _measure(v, batch.end) for k, v in by_site.items()}
    return {
        "by_build": build_reports,
        "by_site": site_reports,
        "active_devices": devices,
        "start": batch.start,
        "end": batch.end,
        "overall": total,
        "adoption": {build: ratio(n, devices) for build, n in builds.items()},
        "cohorts": details,
        "hold": any(
            row["status"] == "hold"
            for row in [total, *details, *build_reports.values(), *site_reports.values()]
        ),
    }
