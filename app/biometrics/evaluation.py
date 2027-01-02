"""Compute aggregate error rates from a locked evaluation. No images or identities."""

import argparse
import json
import math
import re
import sys
from pathlib import Path

METRICS = ("far", "frr", "apcer_print", "apcer_screen", "bpcer")


def evaluate(counts, limits=None):
    """Counts are [errors, trials]. Limits apply to the upper Wilson 95% bound."""
    if not isinstance(counts, dict) or set(counts) != set(METRICS):
        raise ValueError("Incomplete evaluation")
    if limits is not None and (not isinstance(limits, dict) or set(limits) != set(METRICS)):
        raise ValueError("Incomplete risk limits")
    report = {}
    for name in METRICS:
        pair = counts[name]
        if not isinstance(pair, list) or len(pair) != 2 or any(type(n) is not int for n in pair):
            raise ValueError("Expected two integer counts per metric")
        errors, n = pair
        if n <= 0 or not 0 <= errors <= n:
            raise ValueError("Invalid sample counts")
        p = errors / n
        z = 1.959963984540054
        center = p + z**2 / (2 * n)
        margin = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2))
        scale = 1 + z**2 / n
        upper = min(1.0, (center + margin) / scale)
        row = {
            "errors": errors,
            "trials": n,
            "rate": p,
            "ci95": [max(0.0, (center - margin) / scale), upper],
        }
        if limits is not None:
            limit = limits[name]
            if type(limit) not in (float, int) or not 0 <= limit <= 1:
                raise ValueError("Invalid risk limit")
            row.update(limit=limit, within_limit=upper <= limit)
        report[name] = row
    return report


def _exact_fields(value, fields):
    if not isinstance(value, dict) or set(value) != set(fields):
        raise ValueError("Unexpected fields")


def evaluate_plan(plan, sample):
    """Check every predefined cohort independently. Never authorize deployment."""
    _exact_fields(plan, {"configuration", "groups", "minimum_trials", "limits"})
    _exact_fields(sample, {"configuration", "groups"})
    config = plan["configuration"]
    if (
        not isinstance(config, str)
        or not re.fullmatch(r"[a-f0-9]{64}", config)
        or config != sample["configuration"]
    ):
        raise ValueError("Configuration mismatch")
    groups = plan["groups"]
    if (
        not isinstance(groups, list)
        or not groups
        or any(not isinstance(g, str) or not re.fullmatch(r"G[0-9]{3}", g) for g in groups)
        or len(groups) != len(set(groups))
    ):
        raise ValueError("Invalid cohort list")
    _exact_fields(sample["groups"], groups)
    _exact_fields(plan["limits"], METRICS)
    minimum = plan["minimum_trials"]
    _exact_fields(minimum, METRICS)
    if any(type(n) is not int or n < 1 for n in minimum.values()):
        raise ValueError("Invalid sample minimum")

    results = {}
    blockers = []
    outstanding = ("unresolved_captures", "unresolved_reviews")
    for group in groups:
        row = sample["groups"][group]
        _exact_fields(row, {"counts", *outstanding})
        for field in outstanding:
            if type(row[field]) is not int or row[field] < 0:
                raise ValueError("Invalid unresolved count")
            if row[field]:
                blockers.append(f"{group}.{field}")
        metrics = evaluate(row["counts"], plan["limits"])
        for name, metric in metrics.items():
            metric["minimum_trials"] = minimum[name]
            if metric["trials"] < minimum[name]:
                blockers.append(f"{group}.{name}.sample")
            if not metric["within_limit"]:
                blockers.append(f"{group}.{name}.limit")
        results[group] = {**row, "counts": metrics}
    return {
        "decision": "hold" if blockers else "review_only",
        "blockers": blockers,
        "groups": results,
    }


def _unique_object(fields):
    obj = dict(fields)
    if len(fields) != len(obj):
        raise ValueError("Duplicate key")
    return obj


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, help="Locked evaluation plan for all cohorts")
    args = parser.parse_args(argv)
    try:
        request = json.load(sys.stdin, object_pairs_hook=_unique_object)
        if args.plan is not None:
            with args.plan.open(encoding="utf-8") as stream:
                plan = json.load(stream, object_pairs_hook=_unique_object)
            output = evaluate_plan(plan, request)
        else:
            if not isinstance(request, dict) or set(request) - {"counts", "limits"}:
                raise ValueError
            output = evaluate(request["counts"], request.get("limits"))
    except (KeyError, ValueError, OverflowError, OSError, RecursionError):
        print("Invalid aggregate evaluation or plan.", file=sys.stderr)
        return 2
    print(json.dumps(output, allow_nan=False))
    return int(output.get("decision") == "hold")


if __name__ == "__main__":
    sys.exit(main())
