"""Read-only comparison of the running secondary and a proposed promotion .env."""

import argparse
import json
import os
import runpy
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def require(ok, label):
    if not ok:
        raise SystemExit("Promotion blocked: " + label)


def compare(current, candidate):
    old = current["services"]
    new = candidate["services"]
    require(("nginx" in old) == ("nginx" in new), "retain ingress mode")
    if "nginx" in old:
        for key in ("APP_URL", "API_URL"):
            require(old["nginx"]["environment"][key] == new["nginx"]["environment"][key], key)
        require(old["nginx"]["ports"] == new["nginx"]["ports"], "retain ingress ports")
    require(("pgbouncer" in old) == ("pgbouncer" in new), "retain database routing")
    profile = old["preflight"]["environment"].get("CLUSTER_CAPACITY_PROFILE", "standard")
    for services in (old, new):
        for service in ("postgres", "redis", "api", "preflight"):
            require(
                services[service]["environment"].get("CLUSTER_CAPACITY_PROFILE", "standard")
                == profile,
                "retain capacity profile",
            )
        for service in ("api", "preflight"):
            require(
                services[service]["environment"].get("CLUSTER_PGBOUNCER", "0")
                == ("1" if "pgbouncer" in services else "0"),
                "inconsistent pool routing",
            )
    if profile == "32cpu128gb":
        require(new["reports-worker"].get("mem_limit"), "missing primary capacity overlay")
    require(set(old) - {"nginx", "pgbouncer"} == {"postgres", "redis", "web", "api", "preflight"}, "expected secondary")
    require("grants" in new and "migrate" in new, "missing primary jobs")
    require(current["name"] == candidate["name"], "retain secondary project")
    before = old["preflight"]["environment"]
    after = new["preflight"]["environment"]
    require(before["EXPECTED_NODE"] == "secondary" and after["EXPECTED_NODE"] == "primary", "roles")
    for key, peer in (
        ("PRIMARY_BIND_IP", "REPLICA_BIND_IP"),
        ("REPLICA_BIND_IP", "PRIMARY_BIND_IP"),
    ):
        require(before[key] == after[peer], "swap both IPs")
    for key, val in old["api"]["environment"].items():
        if key not in {"CLUSTER_NODE", "DATABASE_URL", "REDIS_URL"}:
            require(new["api"]["environment"].get(key) == val, key)
    for key in (
        "REDIS_PASSWORD",
        "REDIS_REPL_PASSWORD",
        "ATTENDANCE_API_PASSWORD",
        "ATTENDANCE_REPLICA_PASSWORD",
    ):
        require(before[key] == after[key], key)
    for key in ("postgres_data", "redis_data"):
        target = candidate["volumes"][key]
        require(target.get("external") and target["name"] == current["volumes"][key]["name"], key)
    require(
        new["postgres"]["environment"]["PGDATA"] == "/var/lib/postgresql/data/replica",
        "promoted PGDATA",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    path = parser.parse_args().candidate.resolve()
    require(not path.is_relative_to(ROOT), "store candidate outside checkout")

    def docker(*args):
        return subprocess.check_output(
            ["docker", "--context", "default", *args],
            cwd=ROOT,
            env={k: os.environ[k] for k in ("HOME", "PATH")},
            text=True,
            timeout=30,
            stderr=subprocess.DEVNULL,
        ).strip()

    gate = runpy.run_path(str(ROOT / "docker/cluster-check.py"))
    revisions = gate["checkout"](ROOT)

    def render(file):
        require(
            file.is_file() and not file.is_symlink() and not file.stat().st_mode & 0o077,
            "private .env required",
        )
        model = json.loads(docker("compose", "--env-file", str(file), "config", "--format", "json"))
        gate["check"](model["services"]["preflight"]["environment"], revisions)
        return model

    current = render(ROOT / ".env")
    compare(current, render(path))
    for service, volume, destination in (
        ("postgres", "postgres_data", "/var/lib/postgresql/data"),
        ("redis", "redis_data", "/data"),
    ):
        cid = docker("compose", "ps", "-q", service)
        require(cid and len(cid.splitlines()) == 1, "expected running " + service)
        info = json.loads(docker("inspect", cid))[0]
        expected = current["volumes"][volume]["name"]
        mounts = [m.get("Name") for m in info["Mounts"] if m["Destination"] == destination]
        require(mounts == [expected], "live " + volume)
        live = dict(item.split("=", 1) for item in info["Config"]["Env"] if "=" in item)
        for key, value in current["services"][service]["environment"].items():
            require(live.get(key) == value, "live " + service + " configuration")
    print(
        "Configuration matches running secondary. External fencing and recovery approval still required."
    )


if __name__ == "__main__":
    try:
        main()
    except (KeyError, TypeError, OSError, ValueError, subprocess.SubprocessError):
        raise SystemExit(
            "Promotion blocked: checkout, Compose, settings or container inspection failed"
        ) from None
