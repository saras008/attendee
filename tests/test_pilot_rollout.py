import json
import unittest
from datetime import UTC, datetime, timedelta
from uuid import UUID

from app.services.pilot_rollout import PREREQUISITES, ROLES, Expansion, Pilot, expansion, pilot
from scripts.pilot_metrics import DEMO_ORG, synthetic

STAGING = "staging:" + "a" * 64
RELEASE = "production:" + "b" * 64


def window(n):
    data = synthetic()
    start = datetime(2026, 1, 1, tzinfo=UTC) + timedelta(days=n)
    end = start + timedelta(days=1)
    data.update(start=start.isoformat(), end=end.isoformat())
    c = data["cohorts"][0]
    c["reported"] = dict.fromkeys(c["reported"], end.isoformat())
    s = c["submissions"][0]
    s.update(
        submitted=start.isoformat(),
        eligible_sync=start.isoformat(),
        transaction=str(UUID(int=n + 100)),
    )
    r = c["receipts"][0]
    r.update(
        transaction=s["transaction"],
        assignment=str(UUID(int=n + 200)),
        receipt=str(UUID(int=n + 300)),
        server_record=str(UUID(int=n + 400)),
        restored_record=str(UUID(int=n + 400)),
        accepted=start.isoformat(),
    )
    c.update(submissions=[s], receipts=[r], crashed_sessions=0)
    return data


def fixture():
    days = [
        {
            "candidate": STAGING,
            "participants": 5 if n < 3 else 15 if n < 7 else 20,
            "shifts": 1,
            "reconciled": 1,
            "audit": f"EV-{n + 1000}",
            "night": n == 5,
            "poor_network": n == 6,
            "independent_review": True,
            "payroll_reconciled": True,
            "authentication_ok": True,
            "metrics": window(n),
        }
        for n in range(14)
    ]
    permit = {
        "decision": "approved",
        "scope_sha256": "a" * 64,
        "version": "1.0.0",
        "organization": str(DEMO_ORG),
        "sites": [str(UUID(int=2))],
        "candidate": STAGING,
        "build": 10,
        "owner": "synthetic",
        "max_participants": 50,
        "approved_at": "2026-01-01T00:00:00Z",
        "approval_ref": "EV-1200",
        "blockers": [],
    }
    return {"permit": permit, "days": days, "emergency_drill": "EV-1201"}


def request():
    data = {
        "pilot": fixture(),
        "candidate": RELEASE,
        "artifact_link": "EV-1300",
        "approvals": {
            role: {
                "candidate": RELEASE,
                "evidence": f"EV-{n + 3000}",
                "at": "2026-02-01T00:00:00Z",
                "approved": True,
            }
            for n, role in enumerate(sorted(ROLES))
        },
        "capacity": [
            {
                "evidence": "EV-5000",
                "production_equivalent": True,
                "registered": 50,
                "people": 50,
                "unique_received": 50,
                "retries": 50,
                "not_started": 0,
                "reconciled": True,
                "success_ratio": 1.0,
                "sync_p95_ms": 60000,
                "drain_with_retries_s": 600,
                "retry_schedule": "inline",
            }
        ],
        "prerequisites": {
            ticket: f"EV-{n + 2000}" for n, ticket in enumerate(sorted(PREREQUISITES))
        },
        "rollback_drill": "EV-6000",
        "requested_percent": 5,
        "target_accounts": 50,
        "target_transactions": 50,
        "stages": [],
    }

    return sign(data)


def sign(data):
    digest = run({**data, "approvals": {}})["scope_sha256"]
    for vote in data["approvals"].values():
        vote["scope_sha256"] = digest
    return data


def run(data):
    if "pilot" in data:
        return expansion(Expansion.model_validate_json(json.dumps(data)), DEMO_ORG)
    return pilot(Pilot.model_validate_json(json.dumps(data)), DEMO_ORG)


class Tests(unittest.TestCase):
    def test_night_checkout_and_cross_day_duplicates(self):
        data = fixture()
        day = data["days"][5]["metrics"]
        first = day["cohorts"][0]
        submitted = (datetime.fromisoformat(day["end"]) - timedelta(hours=3)).isoformat()
        first["submissions"][0].update(submitted=submitted, eligible_sync=submitted)
        arrival = first["receipts"][0]
        arrival["accepted"] = submitted
        departure = data["days"][6]["metrics"]["cohorts"][0]["receipts"][0]
        departure.update(
            action="out",
            assignment=arrival["assignment"],
            server_record=arrival["server_record"],
            restored_record=arrival["server_record"],
        )
        self.assertEqual(run(data)["decision"], "review_only")
        departure["action"] = "in"
        self.assertIn("day_7:cross_day_duplicate", run(data)["blockers"])
        departure.update(action="out", assignment=str(UUID(int=8000)))
        self.assertIn("day_7:cross_day_duplicate", run(data)["blockers"])

    def test_fourteen_days(self):
        data = fixture()
        self.assertEqual(run(data)["decision"], "review_only")
        data["days"].pop()
        self.assertEqual(run(data)["decision"], "hold")

    def test_bad_scope_blocks_without_reporting(self):
        data = fixture()
        data["permit"]["organization"] = str(UUID(int=7))
        self.assertEqual(run(data)["days"], [])

    def test_incident_stops_growth(self):
        data = fixture()
        m = data["days"][1]["metrics"]
        m["cohorts"][0]["incidents"] = [{"severity": "SEV-1", "detected": m["start"]}]
        self.assertIn("day_2:Q18", run(data)["blockers"])

    def test_limit_and_reconciliation(self):
        for change in [
            {"participants": 11},
            {"independent_review": False},
            {"payroll_reconciled": False},
            {"reconciled": 0},
        ]:
            data = fixture()
            data["days"][0].update(change)
            self.assertEqual(run(data)["decision"], "hold")

    def test_repeated_day(self):
        data = fixture()
        data["days"][1] = data["days"][0]
        self.assertIn("day_2:calendar", run(data)["blockers"])
        self.assertIn("day_2:cross_day_duplicate", run(data)["blockers"])

    def test_capacity_control(self):
        data = request()
        self.assertEqual(run(data)["decision"], "review_only")
        for change in [
            {"sync_p95_ms": 125093.2},
            {"production_equivalent": False},
            {"retry_schedule": "after_first_pass"},
        ]:
            data = request()
            data["capacity"][0].update(change)
            self.assertIn("capacity_38", run(data)["blockers"])
        data = request()
        data["target_accounts"] = 51
        self.assertIn("capacity_38", run(data)["blockers"])

    def test_approval_and_p1(self):
        data = request()
        del data["approvals"]["hr"]
        del data["prerequisites"]["27"]
        self.assertEqual(set(run(data)["blockers"]), {"approvals", "missing_p1"})

    def test_changed_scope_requires_new_approvals(self):
        data = request()
        data["rollback_drill"] = "EV-9999"
        self.assertEqual(run(data)["blockers"], ["approvals"])
        self.assertEqual(run(sign(data))["decision"], "review_only")
        data["target_accounts"] = 51
        self.assertIsNone(run(data)["scope_sha256"])

    def test_stage_and_crash(self):
        data = request()
        data["requested_percent"] = 20
        self.assertIn("stage_sequence", run(data)["blockers"])
        data["stages"] = [
            {
                "percent": 5,
                "authentication_ok": True,
                "attendance_ok": True,
                "queue_reconciled": True,
                "audit": "EV-8000",
                "metrics": window(14),
            }
        ]
        self.assertIn("approvals", run(data)["blockers"])
        self.assertEqual(run(sign(data))["decision"], "review_only")
        data["stages"][0]["metrics"]["cohorts"][0]["crashed_sessions"] = 1
        self.assertIn("stage_5:crash_increase", run(data)["blockers"])

    def test_reuse_across_pilot_and_rollout_windows(self):
        data = request()
        data["requested_percent"] = 50
        for n, percent in enumerate([5, 20]):
            data["stages"].append(
                {
                    "percent": percent,
                    "authentication_ok": True,
                    "attendance_ok": True,
                    "queue_reconciled": True,
                    "audit": f"EV-{n + 7000}",
                    "metrics": window(n + 14),
                }
            )
        first = data["stages"][0]["metrics"]["cohorts"][0]["receipts"][0]
        last = data["stages"][1]["metrics"]["cohorts"][0]["receipts"][0]
        for source in [data["pilot"]["days"][-1]["metrics"]["cohorts"][0]["receipts"][0], first]:
            saved = last.copy()
            last["receipt"] = source["receipt"]
            self.assertIn("stage_20:cross_stage_duplicate", run(data)["blockers"])
            last.update(saved)
            last.update(
                server_record=source["server_record"], restored_record=source["restored_record"]
            )
            self.assertIn("stage_20:cross_stage_duplicate", run(data)["blockers"])
            last.update(assignment=source["assignment"], action="out")
            self.assertEqual(run(sign(data))["decision"], "review_only")
            last.update(saved)

    def test_scope_and_dates(self):
        data = fixture()
        data["permit"]["scope_sha256"] = None
        self.assertIn("permit_34", run(data)["blockers"])
        data = request()
        data["approvals"]["product"]["at"] = "2999-01-01T00:00:00Z"
        self.assertIn("approvals", run(data)["blockers"])
        data = fixture()
        data["days"][0]["metrics"] = window(400000)
        self.assertIn("day_1:future", run(data)["blockers"])

    def test_halt_and_recheck_after_recovery(self):
        data = request()
        data["requested_percent"] = None
        for n, percent in enumerate([5, 20, 50, 100]):
            data["stages"].append(
                {
                    "percent": percent,
                    "authentication_ok": True,
                    "attendance_ok": True,
                    "queue_reconciled": True,
                    "audit": f"EV-{8000 + n}",
                    "metrics": window(n + 14),
                }
            )
        stage = data["stages"][2]
        stage.update(authentication_ok=False, queue_reconciled=False)
        self.assertIn("stage_50:incident", run(data)["blockers"])
        stage.update(authentication_ok=True, queue_reconciled=True, audit="EV-9001")
        self.assertEqual(run(sign(data))["decision"], "review_only")
