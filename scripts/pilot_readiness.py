"""Ticket 34. Check recorded pilot decisions without changing any live setting."""

import argparse
import csv
import hashlib
import io
import json
import re
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

from scripts import mobile_uat, release_review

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


def reference(value):
    return isinstance(value, str) and re.fullmatch("EV-[0-9]{4,9}", value) is not None


def valid_id(value):
    try:
        return isinstance(value, str) and str(UUID(value)) == value and UUID(value).int != 0
    except ValueError:
        return False


def stamp(directory):
    pair = json.loads(
        (directory / "verification.json").read_bytes(), object_pairs_hook=release_review.unique
    )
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


CONTROLS = {
    "deployment": (
        "deployment",
        "https firewall secure_cookies internal_ports clock_sync admin_mfa secrets_reviewed monitoring ready",
        "",
    ),
    "backup": (
        "26_off_host_backups",
        "off_host encrypted evidence_backed_up age_alerts retention",
        "full_at changes_at",
    ),
    "restore": (
        "26_restore",
        "off_host pitr reconciled",
        "tested_at proofs missing duplicates rpo_seconds rto_seconds",
    ),
    "rollback": (
        "37_rollback",
        "forward_schema old_client_ok new_client_ok",
        "previous_api previous_build pending_before restored missing duplicates",
    ),
}


def operations_template():
    data = dict.fromkeys(("candidate", "organization", "api_revision", "mobile_revision"))
    for section, (_, flags, fields) in CONTROLS.items():
        data[section] = dict.fromkeys(["evidence", *flags.split(), *fields.split()])
    return data


def operation_errors(data, candidate, org, revisions, pair, proof, now):
    expected = operations_template()
    if (
        not isinstance(data, dict)
        or data.keys() != expected.keys()
        or not revisions
        or not candidate
        or not org
        or (data["candidate"], data["organization"], data["api_revision"], data["mobile_revision"])
        != (candidate, org, *revisions)
    ):
        return ["operations"]

    def recent(stamp, limit):
        moment = datetime.fromisoformat(stamp)
        return moment.tzinfo and timedelta() <= now - moment <= limit

    def count(value, minimum=0, maximum=None):
        return type(value) is int and value >= minimum and (maximum is None or value <= maximum)

    errors = []
    for section, (ref, flags, _) in CONTROLS.items():
        row = data[section]
        valid = (
            isinstance(row, dict)
            and row.keys() == expected[section].keys()
            and row["evidence"] == proof.get(ref)
            and all(row[f] is True for f in flags.split())
        )
        if valid and section in ("rollback", "restore"):
            valid = all(count(row[k], 0, 0) for k in ("missing", "duplicates"))
        if valid and section == "backup":
            valid = recent(row["full_at"], timedelta(days=1)) and recent(
                row["changes_at"], timedelta(minutes=15)
            )
        if valid and section == "restore":
            valid = (
                recent(row["tested_at"], timedelta(days=31))
                and count(row["proofs"], 1)
                and count(row["rpo_seconds"], 0, 900)
                and count(row["rto_seconds"], 1, 7200)
            )
        if valid and section == "rollback":
            valid = (
                re.fullmatch("[0-9a-f]{40}", row["previous_api"])
                and row["previous_api"] != revisions[0]
                and count(row["previous_build"], 1, pair["build"] - 1)
                and pair.get("previous_build", row["previous_build"]) == row["previous_build"]
                and count(row["pending_before"], 1)
                and count(row["restored"], 1)
                and row["pending_before"] == row["restored"]
            )
        if not valid:
            errors.append("operations." + section)
    return errors


def evaluate(
    record,
    directory,
    uat,
    pin=None,
    *,
    endpoint=None,
    ci=None,
    operations=None,
    revisions=None,
    now=None,
):
    now = now or datetime.now(UTC)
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
    try:
        if not ci or not revisions:
            raise ValueError
        chain = json.loads(ci.read_bytes(), object_pairs_hook=release_review.unique)
        if (
            not isinstance(chain, dict)
            or not isinstance(chain.get("jobs"), dict)
            or chain != release_review.receipt(chain["jobs"], *revisions, chain["ref"])
        ):
            raise ValueError
    except (OSError, ValueError, KeyError, TypeError):
        blocked.append("ci_receipt")
    pair = {}
    try:
        if not directory:
            raise ValueError
        metadata = stamp(directory)
        release_review.require_staging_endpoint(endpoint)
        if (
            not revisions
            or metadata["mobile_revision"] != revisions[1]
            or metadata["device_proofs"] is not True
            or metadata["api_base_url_sha256"] != hashlib.sha256(endpoint.encode()).hexdigest()
        ):
            raise ValueError
        verify_signer(directory, metadata, pin)
        pair = metadata
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        blocked.append("staging_pair")
    candidate = "staging:" + pair["sha256"]["internal.apk"] if pair else None
    try:
        if not operations:
            raise ValueError
        ops = json.loads(operations.read_bytes(), object_pairs_hook=release_review.unique)
        blocked.extend(operation_errors(ops, candidate, org, revisions, pair, proof, now))
    except (OSError, ValueError, TypeError, OverflowError):
        blocked.append("operations")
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
        # Live backup watermarks refresh during review. Always check their freshness
        # above and bind the reviewed monitoring source and controls to approvals.
        controls = {
            key: value
            for key, value in ops["backup"].items()
            if key not in ("full_at", "changes_at")
        }
        material = {
            "operations": {**ops, "backup": controls},
            "ci": chain,
            "scope": scope,
            "pair": pair,
            "uat_sha256": uat_sha,
        }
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
                if (
                    moment.tzinfo
                    and datetime.fromisoformat(ops["restore"]["tested_at"]) <= moment <= now
                ):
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
        "approved_at": None if blocked else times["product"].isoformat(),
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
    parser.add_argument("action", choices=("init", "init-operations", "check"))
    parser.add_argument("register", type=Path)
    parser.add_argument("--pair", type=Path)
    parser.add_argument("--uat", type=Path)
    parser.add_argument("--staging-pin")
    parser.add_argument("--endpoint")
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--operations", type=Path)
    args = parser.parse_args()
    try:
        if args.action != "check":
            with args.register.open("x", encoding="utf-8") as stream:
                json.dump(
                    template() if args.action == "init" else operations_template(), stream, indent=2
                )
                stream.write("\n")
            return
        revisions = None
        if args.receipt:
            git = release_review.git
            try:
                mobile = git("rev-parse", "HEAD:mobile")
                if not git("status", "--porcelain", "--ignore-submodules=none") and mobile == git(
                    "-C", "mobile", "rev-parse", "HEAD"
                ):
                    revisions = (git("rev-parse", "HEAD"), mobile)
            except (OSError, subprocess.SubprocessError):
                pass
        result = evaluate(
            json.loads(args.register.read_bytes(), object_pairs_hook=release_review.unique),
            args.pair,
            args.uat,
            args.staging_pin,
            endpoint=args.endpoint,
            ci=args.receipt,
            operations=args.operations,
            revisions=revisions,
        )
    except (OSError, ValueError):
        parser.error("Register tidak terbaca, tidak sah atau sudah ada. Tahan pilot.")
    print(json.dumps(result, indent=2))
    if result["decision"] != "approved":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
