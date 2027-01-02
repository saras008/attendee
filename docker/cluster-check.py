"""Offline Compose startup check. All failures deliberately omit supplied values."""

import base64
import json
import os
import re
import runpy
import subprocess
from ipaddress import IPv4Address, IPv4Network
from pathlib import Path
from urllib.parse import urlsplit


def require(condition, label):
    if not condition:
        raise SystemExit(f"Cluster preflight failed ({label})")


def checkout(root):
    def git(*args):
        return subprocess.check_output(
            ["git", "--no-optional-locks", "-c", f"safe.directory={root}", *args],
            cwd=root,
            stderr=subprocess.DEVNULL,
            text=True,
            env={"PATH": os.environ["PATH"], "HOME": "/tmp", "GIT_CONFIG_NOSYSTEM": "1"},
        ).strip()

    require(not git("status", "--porcelain", "--ignore-submodules=none"), "dirty checkout")
    return git("rev-parse", "HEAD"), git("rev-parse", "HEAD:mobile")


def check(env, revisions):
    root = Path("/checkout") if __name__ == "__main__" else Path(__file__).resolve().parents[1]
    limits = runpy.run_path(str(root / "app/core/pool_limits.py"))["api_limits"]
    require(env.get("DASHBOARD_CACHE_TTL_SECONDS", "0") in set("012345"), "dashboard cache TTL")
    require("API_WORKERS" in env, "API_WORKERS")
    try:
        limits(env)
    except ValueError:
        raise SystemExit("Cluster preflight failed (pool configuration)") from None
    node = env["EXPECTED_NODE"]
    require(env["CLUSTER_NODE"] == node, "node selection")
    hosts = [IPv4Address(env[key]) for key in ("PRIMARY_BIND_IP", "REPLICA_BIND_IP")]
    subnet = IPv4Network(env["ATTENDANCE_DB_CIDR"])
    private = [IPv4Network(n) for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")]
    require(subnet.prefixlen == 24 and any(subnet.subnet_of(n) for n in private), "subnet")
    require(
        len(set(hosts)) == 2
        and all(any(h in n for n in private) and h not in subnet for h in hosts),
        "private addresses",
    )
    for key in ("APP_URL", "ATTENDANCE_EVIDENCE_S3_ENDPOINT_URL"):
        url = urlsplit(env[key])
        require(
            url.scheme == "https"
            and url.hostname
            and "." in url.hostname
            and not (url.username or url.password or url.query or url.fragment or url.path),
            key,
        )
    secrets = []
    for name, value in env.items():
        if name.endswith("_PASSWORD") or name in ("SECRET_KEY", "DEVICE_WEB_BFF_KEY"):
            require(re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value), name)
        elif name in ("STORAGE_SECRET_KEY", "DATABASE_BACKUP_KEY"):
            require(len(base64.b64decode(value, validate=True)) == 32, name)
        else:
            continue
        secrets.append(value)
    require(len(set(secrets)) == len(secrets), "credential reuse")
    head, mobile = revisions
    ci = json.loads(base64.b64decode(env["CI_RECEIPT_B64"], validate=True))
    require(
        re.fullmatch("[a-f0-9]{40}", head)
        and head == env["CLUSTER_RELEASE"] == ci["api"]
        and re.fullmatch("[a-f0-9]{40}", mobile)
        and ci["mobile"] == mobile
        and ci["ref"] == "refs/heads/main",
        "checkout and CI revisions",
    )
    jobs = ["backend", "frontend", "mobile", "security", "recovery", "staging"]
    require(ci["jobs"] == {job: {"result": "success"} for job in jobs}, "CI jobs")


if __name__ == "__main__":
    try:
        check(os.environ, checkout(Path("/checkout")))
    except (KeyError, ValueError, OSError, TypeError, subprocess.CalledProcessError):
        raise SystemExit("Cluster preflight failed (checkout, encoding or input)") from None
    print("Cluster preflight passed")
