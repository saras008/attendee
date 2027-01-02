"""Offline evidence review. No deployment, authority or collection from devices."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, PositiveInt

from app.services.pilot_metrics import Export, Record, evaluate

Ref = Annotated[str, Field(pattern=r"^EV-[0-9]{4,9}$")]
Candidate = Annotated[str, Field(pattern=r"^staging:[a-f0-9]{64}$")]
Release = Annotated[str, Field(pattern=r"^production:[a-f0-9]{64}$")]
STEPS = [5, 20, 50, 100]
ROLES = {"engineering", "qa", "infrastructure", "security_privacy", "hr", "operations", "product"}
PREREQUISITES = {
    "06",
    "09",
    "10",
    "12",
    "13",
    "14",
    "15",
    "16",
    "17",
    "19",
    "21",
    "22",
    "23",
    "27",
    "38",
}
TIERS = [(50, 50), (1000, 300), (5000, 1500), (10000, 3000)]


class Permit(Record):
    decision: Literal["approved", "hold"]
    organization: UUID
    sites: list[UUID]
    build: PositiveInt
    version: Annotated[str, Field(pattern=r"^[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}$")]
    scope_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None
    candidate: Candidate
    owner: Annotated[str, Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")]
    max_participants: PositiveInt
    approved_at: AwareDatetime | None = None
    approval_ref: Ref | None
    blockers: list[str]


class Day(Record):
    candidate: Candidate
    participants: PositiveInt
    shifts: PositiveInt
    reconciled: int = Field(ge=0)
    audit: Ref
    night: bool
    poor_network: bool
    independent_review: bool
    payroll_reconciled: bool
    authentication_ok: bool
    metrics: Export


class Pilot(Record):
    permit: Permit
    emergency_drill: Ref | None
    days: list[Day] = Field(max_length=14)


def assess(batch, organization, build, issues, key):
    if batch.end > datetime.now(UTC):
        issues.append(f"{key}:future")
    if batch.organization != organization or {c.build for c in batch.cohorts} != {build}:
        issues.append(f"{key}:scope")
        return None
    report = evaluate(batch, organization=organization)
    if report["hold"] or not report["active_devices"]:
        issues.append(f"{key}:Q18")
    if report["overall"]["pending"]:
        issues.append(f"{key}:unresolved_queue")
    for incident in report["overall"]["incidents"]:
        if incident["escalate"]:
            issues.append(f"{key}:response_overdue")
    return report


class _EvidenceHistory:
    """Track reuse across windows, while allowing retries inside one window."""

    def __init__(self):
        self.transactions = set()
        self.actions = set()
        self.receipts = set()
        self.record_scopes = {}

    def duplicate(self, batch: Export) -> bool:
        txs = {s.transaction for c in batch.cohorts for s in c.submissions}
        keys = {(r.assignment, r.action) for c in batch.cohorts for r in c.receipts}
        ids = {r.receipt for c in batch.cohorts for r in c.receipts}
        # A night shift can legitimately reuse the check-in record on checkout.
        # Reusing a record in another assignment or site is never legitimate.
        mismatch = False
        for group in batch.cohorts:
            for receipt in group.receipts:
                scope_key = (receipt.assignment, group.site)
                if self.record_scopes.setdefault(receipt.server_record, scope_key) != scope_key:
                    mismatch = True
        duplicate = bool(
            self.transactions & txs or self.actions & keys or self.receipts & ids or mismatch
        )
        self.transactions.update(txs)
        self.actions.update(keys)
        self.receipts.update(ids)
        return duplicate


def pilot(data: Pilot, organization: UUID):
    return _pilot(data, organization, _EvidenceHistory())


def _pilot(data: Pilot, organization: UUID, history: _EvidenceHistory):
    permit = data.permit
    issues = []
    sites = set(permit.sites)
    if (
        permit.decision != "approved"
        or not permit.scope_sha256
        or not permit.approval_ref
        or permit.approved_at is None
        or permit.approved_at > datetime.now(UTC)
        or permit.blockers
        or permit.organization != organization
        or not 1 <= len(sites) == len(permit.sites) <= 2
        or permit.max_participants > 50
    ):
        return {"decision": "hold", "blockers": ["permit_34"], "days": []}
    reports = []
    observed = set()
    previous = None
    for n, day in enumerate(data.days, 1):
        key = f"day_{n}"
        batch = day.metrics
        if batch.start < permit.approved_at:
            issues.append(f"{key}:before_approval")
            break
        scope = {c.site for c in batch.cohorts}
        if day.candidate != permit.candidate or not scope <= sites:
            issues.append(f"{key}:scope")
            break
        observed.update(scope)
        if batch.end - batch.start != timedelta(days=1) or (previous and batch.start != previous):
            issues.append(f"{key}:calendar")
        previous = batch.end
        low, high = (5, 10) if n <= 3 else (15, 25) if n <= 7 else (20, 50)
        if not low <= day.participants <= min(permit.max_participants, high):
            issues.append(f"{key}:participants")
        if (
            day.shifts != day.reconciled
            or not day.independent_review
            or not day.payroll_reconciled
            or not day.authentication_ok
        ):
            issues.append(f"{key}:reconciliation")
        report = assess(batch, organization, permit.build, issues, key)
        if report is None:
            break
        if history.duplicate(batch):
            issues.append(f"{key}:cross_day_duplicate")
        reports.append(
            {
                "day": n,
                "participants": day.participants,
                "shifts": day.shifts,
                "audit": day.audit,
                "reconciled": day.reconciled,
                "night": day.night,
                "poor_network": day.poor_network,
                "metrics": report,
            }
        )
    if len(reports) != 14:
        issues.append("incomplete_14_days")
    if observed != sites or not all(
        any(getattr(d, k) for d in data.days) for k in ("night", "poor_network")
    ):
        issues.append("field_coverage")
    if not data.emergency_drill:
        issues.append("emergency_drill")
    return {
        "decision": "hold" if issues else "review_only",
        "blockers": issues,
        "days": reports,
        "candidate": permit.candidate,
        "build": permit.build,
        "scope_sha256": permit.scope_sha256,
        "version": permit.version,
    }


class Approval(Record):
    evidence: Ref
    candidate: Release
    at: AwareDatetime
    approved: bool
    scope_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None


class Capacity(Record):
    evidence: Ref
    production_equivalent: bool
    registered: PositiveInt
    people: PositiveInt
    sync_p95_ms: float = Field(ge=0)
    drain_with_retries_s: float = Field(gt=0)
    success_ratio: float = Field(ge=0, le=1)
    unique_received: int = Field(ge=0)
    retries: int = Field(ge=0)
    not_started: int = Field(ge=0)
    retry_schedule: str
    reconciled: bool


class Stage(Record):
    percent: int
    authentication_ok: bool
    attendance_ok: bool
    queue_reconciled: bool
    audit: Ref
    metrics: Export


class Expansion(Record):
    pilot: Pilot
    candidate: Release
    artifact_link: Ref
    prerequisites: dict[str, Ref]
    approvals: dict[str, Approval]
    capacity: list[Capacity]
    rollback_drill: Ref
    requested_percent: int | None
    target_accounts: PositiveInt
    target_transactions: PositiveInt
    stages: list[Stage] = Field(max_length=4)


def expansion(data: Expansion, organization: UUID):
    history = _EvidenceHistory()
    base = _pilot(data.pilot, organization, history)
    issues = base["blockers"].copy()
    if issues:
        return {"decision": "hold", "blockers": issues}
    if not PREREQUISITES <= data.prerequisites.keys():
        issues.append("missing_p1")
    chain = [s.percent for s in data.stages]
    target = STEPS[len(chain)] if len(chain) < 4 else None
    if chain != STEPS[: len(chain)] or data.requested_percent != target:
        issues.append("stage_sequence")
    previous = data.pilot.days[-1].metrics.end
    totals = [d["metrics"]["overall"]["crash_free"] for d in base["days"]]
    rate = sum(t["count"] for t in totals) / sum(t["total"] for t in totals)
    reports = []
    for stage in data.stages:
        if stage.metrics.start < previous or not (
            stage.authentication_ok and stage.attendance_ok and stage.queue_reconciled
        ):
            issues.append(f"stage_{stage.percent}:incident")
        previous = stage.metrics.end
        report = assess(
            stage.metrics, organization, data.pilot.permit.build, issues, f"stage_{stage.percent}"
        )
        if report:
            if history.duplicate(stage.metrics):
                issues.append(f"stage_{stage.percent}:cross_stage_duplicate")
            reports.append({"percent": stage.percent, "audit": stage.audit, "metrics": report})
            current = report["overall"]["crash_free"]["percent"]
            if current is None or current < 100 * rate - 1e-10:
                issues.append(f"stage_{stage.percent}:crash_increase")
            if current is not None:
                rate = current / 100
    material = data.model_dump(mode="json", exclude={"approvals"})
    digest = hashlib.sha256(
        json.dumps(material, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    ).hexdigest()
    votes = data.approvals
    if (
        votes.keys() != ROLES
        or len({v.evidence for v in votes.values()}) != 7
        or any(
            not v.approved
            or v.scope_sha256 != digest
            or v.candidate != data.candidate
            or v.at > datetime.now(UTC)
            or v.at < previous
            or v.at > votes["product"].at
            for v in votes.values()
        )
    ):
        issues.append("approvals")
    tiers = [(c.registered, c.people) for c in data.capacity]
    if (
        not tiers
        or tiers != TIERS[: len(tiers)]
        or tiers[-1][0] < data.target_accounts
        or tiers[-1][1] < data.target_transactions
        or any(
            not c.production_equivalent
            or not c.reconciled
            or c.retry_schedule != "inline"
            or c.sync_p95_ms > 60000
            or c.drain_with_retries_s > 600
            or c.not_started
            or c.unique_received != c.people
            or c.retries != c.people
            or c.success_ratio != 1
            for c in data.capacity
        )
    ):
        issues.append("capacity_38")
    return {
        "scope_sha256": None if set(issues) - {"approvals"} else digest,
        "decision": "hold" if issues else "review_only",
        "blockers": issues,
        "candidate": data.candidate,
        "requested_percent": data.requested_percent,
        "observed_stages": reports,
    }
