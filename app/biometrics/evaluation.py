"""Compute aggregate error rates from a locked evaluation. No images or identities."""

import json
import math
import sys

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


if __name__ == "__main__":
    try:
        request = json.load(sys.stdin)
        if not isinstance(request, dict) or set(request) - {"counts", "limits"}:
            raise ValueError
        output = evaluate(request["counts"], request.get("limits"))
    except (KeyError, ValueError, OverflowError):
        sys.exit("Invalid aggregate evaluation. Supply counts and optional limits only.")
    print(json.dumps(output, allow_nan=False))
