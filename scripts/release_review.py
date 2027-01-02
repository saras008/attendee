"""Cross-check a trusted CI receipt, Android staging pair and UAT. Never publish."""

import argparse
import csv
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from urllib.parse import urlsplit

from scripts.mobile_uat import FIELDS, evaluate

JOBS = {"backend", "frontend", "mobile", "security", "recovery", "staging"}


def unique(pairs):
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ValueError("Duplicate key")
    return data


def require(value, message):
    if not value:
        raise ValueError(message)


def require_staging_endpoint(endpoint):
    require(isinstance(endpoint, str), "Missing staging endpoint")
    host = urlsplit(endpoint).hostname or ""
    require(
        re.fullmatch(r"https://[a-z0-9.-]+(?::[0-9]+)?/api/v1/?", endpoint)
        and {"staging", "stg"}.intersection(re.split("[.-]", host))
        and not host.endswith(
            (
                ".test",
                ".invalid",
                ".example",
                ".localhost",
                ".example.org",
                ".example.net",
                ".example.com",
            )
        ),
        "Expected real staging endpoint",
    )


def receipt(jobs, api, mobile, ref):
    require(ref == "refs/heads/main", "Only main is eligible for review")
    require(all(re.fullmatch("[0-9a-f]{40}", v) for v in (api, mobile)), "Invalid revision")
    require(
        set(jobs) == JOBS and all(job["result"] == "success" for job in jobs.values()),
        "CI incomplete or failed",
    )
    return {
        "api": api,
        "mobile": mobile,
        "ref": ref,
        "jobs": {k: {"result": "success"} for k in sorted(JOBS)},
    }


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def review(ci, pair, folder, uat, pin, api, mobile):
    require(ci == receipt(ci["jobs"], api, mobile, ci["ref"]), "Unexpected CI revision")
    require(pair.get("mobile_revision") == mobile, "Dirty or mismatched Android build")
    require(
        pair["environment"] == "staging"
        and pair["package"] == "com.smartattendance.employee.staging",
        "Not staging",
    )
    require(
        re.fullmatch("[a-f0-9]{64}", pin) and pin == pair["certificate_sha256"],
        "Wrong staging signer",
    )
    hashes = {name: sha(folder / name) for name in ("internal.apk", "upload.aab")}
    require(hashes == pair["sha256"], "Changed release file")
    with uat.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        require(reader.fieldnames == FIELDS, "Unexpected UAT columns")
        report = evaluate("staging:" + hashes["internal.apk"], list(reader))
    require(report["criteria_met"], "UAT failed")
    body = {"ci": ci, "pair": pair, "uat_sha256": sha(uat)}
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return {
        "decision": "manual_review_only",
        "evidence_sha256": digest,
        "api": api,
        "mobile": mobile,
    }


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ci", action="store_true")
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--uat", type=Path)
    parser.add_argument("--pin")
    args = parser.parse_args()
    api = git("rev-parse", "HEAD")
    mobile = git("rev-parse", f"{api}:mobile")
    require(
        git("ls-tree", api, "--", "mobile") == f"160000 commit {mobile}\tmobile",
        "Mobile revision must be a submodule commit",
    )
    if args.ci:
        require(os.environ.get("GITHUB_SHA") == api, "Unexpected CI checkout")
        require(
            os.environ.get("GITHUB_EVENT_NAME") in {"push", "workflow_dispatch"},
            "Unexpected CI event",
        )
        result = receipt(
            json.loads(os.environ["JOB_RESULTS"], object_pairs_hook=unique),
            api,
            mobile,
            os.environ["GITHUB_REF"],
        )
    else:
        if not all((args.folder, args.receipt, args.uat, args.pin)):
            parser.error("Supply --folder, --receipt, --uat and --pin")
        require(not git("status", "--porcelain", "--ignore-submodules=none"), "Uncommitted changes")
        require(git("-C", "mobile", "rev-parse", "HEAD") == mobile, "Unexpected mobile checkout")
        folder = args.folder.resolve()
        pair = json.loads((folder / "verification.json").read_text(), object_pairs_hook=unique)
        result = review(
            json.loads(args.receipt.read_text(), object_pairs_hook=unique),
            pair,
            folder,
            args.uat,
            args.pin,
            api,
            mobile,
        )
        # Recheck actual Android manifests and signatures, independent of the JSON.
        subprocess.run(
            ["python3", "scripts/release_pair.py", "recheck", folder, args.pin],
            cwd="mobile",
            check=True,
        )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        csv.Error,
        subprocess.CalledProcessError,
    ):
        raise SystemExit(
            "Release review stopped. Check revisions, CI, artifacts, staging signer and UAT."
        ) from None
