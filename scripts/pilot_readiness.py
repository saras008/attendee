"""Ticket 34. Check recorded pilot decisions without changing any live setting."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from scripts import mobile_uat

EVIDENCE = (
    "28_baseline",
    "02_limited_activation",
    "02_migration",
    "08_session",
    "20_access",
    "25_staging",
    "29_consent",
    "29_retention",
    "29_erasure",
    "29_legal_hold",
    "29_accuracy",
    "29_liveness",
    "29_alternative",
    "03_offline",
    "05_recovery",
    "30_receipts",
    "31_core",
    "07_sos",
    "36_roles",
    "01_distribution",
    "11_diagnostics",
    "32_metrics",
    "32_on_call",
    "24_pilot_capacity",
    "26_off_host_backups",
    "26_restore",
    "33_physical",
    "37_rollback",
    "deployment",
    "contacts",
    "fallback",
    "independent_emergency_review",
    "payroll_reconciliation",
    "stop_conditions",
)
ROLES = ("engineering", "qa", "infrastructure", "security_privacy", "hr", "operations", "product")


def template():
    return {
        "organization": None,
        "sites": [],
        "owner": None,
        "max_participants": None,
        "observation_days": 14,
        "open_sev1": None,
        "open_sev2": None,
        "evidence": dict.fromkeys(EVIDENCE),
        "approvals": {
            key: dict.fromkeys(("decision", "reference", "at", "scope_sha256")) for key in ROLES
        },
    }


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate key")
    return data


def reference(value):
    return isinstance(value, str) and re.fullmatch("EV-[0-9]{4,9}", value) is not None


def valid_id(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        return False


def stamp(directory):
    pair = json.loads((directory / "verification.json").read_bytes(), object_pairs_hook=unique)
    if (
        pair["environment"] != "staging"
        or pair["package"] != "com.smartattendance.employee.staging"
        or type(pair["build"]) is not int
        or not 0 < pair["build"] <= 2100000000
        or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{1,6}\.[0-9]{1,6}", pair["version"])
    ):
        raise ValueError("Invalid staging pair")
    hashes = {}
    for name in ("internal.apk", "upload.aab"):
        path = directory / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError("Missing staging pair")
        with path.open("rb") as stream:
            hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    if pair["sha256"] != hashes:
        raise ValueError("Changed staging pair")
    return pair


def verify_signer(directory, pair, pin):
    if not pin or not re.fullmatch("[a-f0-9]{64}", pin) or pair.get("certificate_sha256") != pin:
        raise ValueError("Untrusted staging signer")
    subprocess.run(
        [sys.executable, "scripts/release_pair.py", "recheck", str(directory.resolve()), pin],
        cwd=Path(__file__).resolve().parents[1] / "mobile",
        check=True,
        capture_output=True,
        timeout=180,
    )


def evaluate(record, directory, uat, pin=None):
    blocked = []
    if not isinstance(record, dict):
        record = {}
    if set(record) != set(template()):
        blocked.append("schema")
    org, sites, owner = record.get("organization"), record.get("sites"), record.get("owner")
    if not valid_id(org):
        org = None
        blocked.append("organization")
    if not (
        isinstance(sites, list)
        and 1 <= len(sites) <= 2
        and all(map(valid_id, sites))
        and len(set(sites)) == len(sites)
    ):
        sites = []
        blocked.append("sites")
    if not isinstance(owner, str) or not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,47}", owner):
        owner = None
        blocked.append("owner")
    cap = record.get("max_participants")
    if type(cap) is not int or not 20 <= cap <= 50:
        cap = None
        blocked.append("max_participants")
    for key, expected in (("open_sev1", 0), ("open_sev2", 0), ("observation_days", 14)):
        if type(record.get(key)) is not int or record[key] != expected:
            blocked.append(key)
    proof = record.get("evidence")
    if not isinstance(proof, dict):
        proof = {}
    if set(proof) - set(EVIDENCE):
        blocked.append("unknown_evidence")
    blocked.extend("evidence." + key for key in EVIDENCE if not reference(proof.get(key)))
    pair = {}
    try:
        if not directory:
            raise ValueError
        metadata = stamp(directory)
        verify_signer(directory, metadata, pin)
        pair = metadata
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        blocked.append("staging_pair")
    candidate = "staging:" + pair["sha256"]["internal.apk"] if pair else None
    uat_sha = None
    try:
        if not uat or not candidate:
            raise ValueError
        raw = uat.read_bytes()
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
        if (
            reader.fieldnames != mobile_uat.FIELDS
            or not mobile_uat.evaluate(candidate, list(reader))["criteria_met"]
        ):
            raise ValueError
        uat_sha = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, csv.Error):
        blocked.append("uat")

    # A revision of any proof, deployment scope or participant cap invalidates prior approvals.
    digest = None
    if not blocked:
        scope = {key: v for key, v in record.items() if key != "approvals"}
        material = {"scope": scope, "pair": pair, "uat_sha256": uat_sha}
        digest = hashlib.sha256(
            json.dumps(material, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
    approvals = record.get("approvals")
    if not isinstance(approvals, dict):
        approvals = {}
    if set(approvals) - set(ROLES):
        blocked.append("unknown_approval")
    times = {}
    for role in ROLES:
        item = approvals.get(role)
        if (
            isinstance(item, dict)
            and set(item) == {"decision", "reference", "at", "scope_sha256"}
            and isinstance(item["at"], str)
            and re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(Z|[+-][0-9]{2}:[0-9]{2})",
                item["at"],
            )
            and digest
            and item.get("scope_sha256") == digest
            and item.get("decision") == "approved"
            and reference(item.get("reference"))
        ):
            try:
                moment = datetime.fromisoformat(item["at"])
                if moment.tzinfo and moment <= datetime.now(UTC):
                    times[role] = moment
                    continue
            except (KeyError, ValueError, TypeError):
                pass
        blocked.append("approvals." + role)
    if len({approvals[role]["reference"] for role in times}) != len(times):
        blocked.append("reused_approval")
    if len(times) == len(ROLES) and times["product"] < max(times.values()):
        blocked.append("product_order")
    return {
        "decision": "hold" if blocked else "approved",
        "blockers": blocked,
        "scope_sha256": digest,
        "approval_ref": None if blocked else approvals["product"]["reference"],
        "organization": org,
        "sites": sites,
        "owner": owner,
        "max_participants": cap,
        "candidate": candidate,
        "build": pair.get("build"),
        "version": pair.get("version"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "check"))
    parser.add_argument("register", type=Path)
    parser.add_argument("--pair", type=Path)
    parser.add_argument("--uat", type=Path)
    parser.add_argument("--staging-pin")
    args = parser.parse_args()
    try:
        if args.action == "init":
            with args.register.open("x", encoding="utf-8") as stream:
                json.dump(template(), stream, indent=2)
                stream.write("\n")
            return
        result = evaluate(
            json.loads(args.register.read_bytes(), object_pairs_hook=unique),
            args.pair,
            args.uat,
            args.staging_pin,
        )
    except (OSError, ValueError):
        parser.error("Register tidak terbaca, tidak sah atau sudah ada. Tahan pilot.")
    print(json.dumps(result, indent=2))
    if result["decision"] != "approved":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
