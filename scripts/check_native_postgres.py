"""Read-only PostgreSQL preflight on a designated Linux staging Compose host."""

import argparse
import hashlib
import json
import platform
import re
import subprocess
from pathlib import Path

# Project cluster images use local peer authentication for the postgres OS user.
# No secrets, connection strings, hostnames or client IPs belong in this report.
SQL = """
SELECT version(), current_setting('server_version_num'),
       (SELECT extversion FROM pg_extension WHERE extname = 'postgis'),
       pg_is_in_recovery(), current_setting('ssl'),
       (SELECT system_identifier FROM pg_control_system()),
       CASE WHEN pg_is_in_recovery() THEN
         NOT pg_is_wal_replay_paused() AND EXISTS (
           SELECT FROM pg_stat_wal_receiver
           WHERE status = 'streaming' AND slot_name = :'slot' AND latest_end_lsn IS NOT NULL)
       ELSE EXISTS (
           SELECT FROM pg_stat_replication r JOIN pg_stat_ssl s USING (pid)
           JOIN pg_replication_slots p ON p.active_pid = r.pid
           WHERE s.ssl AND r.state = 'streaming' AND r.usename = 'attendance_replica'
           AND p.slot_name = :'slot' AND p.slot_type = 'physical')
       END
"""


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def architecture(value):
    aliases = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}
    require(value in aliases, "unsupported CPU architecture")
    return aliases[value]


def docker(*args):
    result = subprocess.run(
        ["docker", "--host=unix:///var/run/docker.sock", *args],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    require(result.returncode == 0, "local Docker or PostgreSQL probe failed")
    return result.stdout.strip()


def inspect(role, project):
    require(platform.system() == "Linux", "run directly on the Linux staging host")
    require(role in ("primary", "secondary"), "invalid role")
    require(re.fullmatch(r"[a-z0-9][a-z0-9_-]*", project), "invalid Compose project")
    cpu = architecture(platform.machine())
    daemon = docker("info", "--format", "{{.Architecture}}")
    require(cpu == architecture(daemon), "Docker daemon CPU differs from host")
    cid = docker(
        "ps",
        "--no-trunc",
        "--quiet",
        "--filter",
        f"label=com.docker.compose.project={project}",
        "--filter",
        "label=com.docker.compose.service=postgres",
    )
    require(re.fullmatch(r"[0-9a-f]{64}", cid), "expected exactly one PostgreSQL container")
    image, health = docker(
        "inspect", "--format", "{{.Image}} {{.State.Health.Status}}", cid
    ).split()
    require(health == "healthy", "PostgreSQL is not healthy")
    require(re.fullmatch(r"sha256:[a-f0-9]{64}", image), "unknown image ID")
    target = docker("image", "inspect", "--format", "{{.Architecture}}", image)
    require(cpu == architecture(target), "non-native PostgreSQL image")
    # Only pass the configured slot through psql's escaped literal interpolation.
    row = docker(
        "exec",
        "--user",
        "postgres",
        "--env",
        "PGOPTIONS=-c default_transaction_read_only=on -c statement_timeout=5000",
        cid,
        "sh",
        "-ec",
        "exec psql -XwAt -h /var/run/postgresql -U attendance -d attendance "
        "-v ON_ERROR_STOP=1 -v slot=\"$RECEIPT_STANDBY\" -f - <<'SQL'\n" + SQL + "\nSQL",
    )
    version, number, postgis, recovery, ssl, system_id, streaming = row.split("|")
    match = re.match(r"PostgreSQL 16\.\d+ .*?on ([^- ]+)-", version)
    require(match and architecture(match[1]) == cpu, "unexpected PostgreSQL binary")
    require(re.fullmatch(r"16\d{4}", number), "expected PostgreSQL 16")
    require(re.fullmatch(r"3\.\d+\.\d+", postgis), "expected installed PostGIS 3")
    require(recovery == ("t" if role == "secondary" else "f"), "unexpected recovery state")
    require(ssl == "on" and streaming == "t", "TLS or replication not ready")
    require(re.fullmatch(r"\d+", system_id), "invalid database identifier")
    return {
        "role": role,
        "architecture": cpu,
        "postgres": number,
        "postgis": postgis,
        "cluster": hashlib.sha256(system_id.encode()).hexdigest(),
        "streaming": True,
    }


def compare(primary, secondary):
    require(primary["role"] == "primary" and secondary["role"] == "secondary", "role mismatch")
    require(primary["streaming"] is True and secondary["streaming"] is True, "not streaming")
    architecture(primary["architecture"])
    for key, pattern in (
        ("cluster", r"[0-9a-f]{64}"),
        ("postgres", r"16\d{4}"),
        ("postgis", r"3\.\d+\.\d+"),
    ):
        require(re.fullmatch(pattern, primary[key]), "invalid " + key)
    for key in ("architecture", "cluster", "postgres", "postgis"):
        require(primary[key] == secondary[key], "different " + key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--role", choices=["primary", "secondary"])
    group.add_argument("--compare", nargs=2, type=Path, metavar=("PRIMARY", "SECONDARY"))
    parser.add_argument("--project")
    args = parser.parse_args()
    try:
        if args.compare:
            compare(*(json.loads(p.read_text()) for p in args.compare))
            print("PostgreSQL reports match")
        else:
            if not args.project:
                parser.error("--project is required for the local check")
            print(json.dumps(inspect(args.role, args.project)))
    except (OSError, KeyError, TypeError, ValueError, subprocess.TimeoutExpired) as error:
        reason = str(error) if type(error) is ValueError else "probe or report unavailable"
        raise SystemExit("PostgreSQL preflight failed: " + reason) from None


if __name__ == "__main__":
    main()
