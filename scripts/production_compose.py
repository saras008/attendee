"""Validate the effective Compose graph before starting an approved production revision."""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
if __package__:
    from .check_receipt_stack import read_env, validate
else:
    from check_receipt_stack import read_env, validate

OVERLAYS = (
    "docker-compose.yml",
    "docker-compose.prod.yml",
    "docker-compose.primary-tls.yml",
    "docker-compose.alert-relay.yml",
)
WORKERS = (
    "cleanup",
    "driver-transfers",
    "backup-worker",
    "photo-worker",
    "notifications-worker",
    "reports-worker",
    "sos-worker",
)
ROLES = ("API", "WORKER", "MIGRATION", "MONITOR", "BACKUP", "REPLICA")


class Blocked(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise Blocked(reason)


def credentials(env):
    require(env.get("APP_ENV") == "production", "APP_ENV")
    require(not any(k.startswith(("COMPOSE_", "DOCKER_")) for k in env), "runtime overrides")
    keys = [
        "POSTGRES_PASSWORD",
        "REDIS_PASSWORD",
        "SECRET_KEY",
        "DEVICE_WEB_BFF_KEY",
        "BOOTSTRAP_ADMIN_PASSWORD",
        *(f"ATTENDANCE_{r}_PASSWORD" for r in ROLES),
    ]
    for key in keys:
        value = env.get(key, "")
        require(
            re.fullmatch(r"[A-Za-z0-9_-]{32,128}", value)
            and len(set(value)) >= 8
            and not re.search("replace|changeme|change-me|placeholder", value, re.IGNORECASE),
            key,
        )
    require(len({env[k] for k in keys}) == len(keys), "credential reuse")
    require(len(base64.b64decode(env["STORAGE_SECRET_KEY"], validate=True)) == 32, "storage key")
    require(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]+", env["PRODUCTION_DB_VOLUME"])
        and env["PRODUCTION_DB_VOLUME"] != "smart-attendance_postgres_recovered_data",
        "dedicated PostgreSQL volume",
    )
    origin = urlsplit(env["APP_URL"])
    require(
        origin.scheme == "https"
        and origin.hostname == env["MONITOR_TLS_HOST"]
        and origin.netloc == origin.hostname
        and not (origin.path or origin.query or origin.fragment)
        and "." in origin.hostname
        and not origin.hostname.endswith((".invalid", ".local", ".test"))
        and origin.hostname != "example.com"
        and not origin.hostname.endswith(".example.com"),
        "public HTTPS origin",
    )
    require(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", env["ACME_EMAIL"]), "ACME_EMAIL")


def compose(path):
    cmd = [
        "docker",
        "--context",
        "default",
        "compose",
        "--project-name",
        "smart-attendance-prod",
        "--env-file",
        str(path),
        "--profile",
        "monitoring",
    ]
    for filename in OVERLAYS:
        cmd.extend(("-f", filename))
    return cmd


def run(command):
    # Never inherit accidental interpolations, remote Docker contexts or output secrets.
    process = subprocess.run(
        command,
        cwd=ROOT,
        env={k: os.environ[k] for k in ("HOME", "PATH")},
        capture_output=True,
        check=False,
    )
    require(process.returncode == 0, "command failed, inspect private service logs")
    return process.stdout


def inspect_graph(graph, env):
    services = graph["services"]
    require(
        graph["volumes"]["postgres_data"].get("external") is True
        and graph["volumes"]["postgres_data"]["name"] == env["PRODUCTION_DB_VOLUME"],
        "database volume",
    )
    for name, service in services.items():
        ports = service.get("ports", [])
        require(not service.get("privileged") and not service.get("network_mode"), "isolation")
        if name == "postgres":
            require(
                len(ports) == 1
                and ports[0].get("host_ip") == env["PRIMARY_BIND_IP"]
                and ports[0]["target"] == 5432
                and str(ports[0]["published"]) == "5432",
                "private primary listener",
            )
        elif name == "caddy":
            require(sorted(str(p["published"]) for p in ports) == ["443", "443", "80"], "TLS edge")
        else:
            require(not ports, "unexpected host port")
        values = service.get("environment", {})
        if name not in ("postgres", "provision", "grants", "database-restore"):
            require(env["POSTGRES_PASSWORD"] not in json.dumps(service), "admin credential leak")
        if name != "migrate":
            require("BOOTSTRAP_ADMIN_PASSWORD" not in values, "bootstrap secret leak")
        if name != "api":
            require("SECRET_KEY" not in values, "signing key leak")
    for name, role in {
        "api": "api",
        "migrate": "migration",
        "service-monitor": "monitor",
        "database-backup": "backup",
        **dict.fromkeys(WORKERS, "worker"),
    }.items():
        service = services[name]
        values = service["environment"]
        db = urlsplit(values["DATABASE_URL"])
        require(
            db.username == "attendance_" + role
            and db.hostname == "postgres"
            and db.password == env["ATTENDANCE_" + role.upper() + "_PASSWORD"]
            and db.path == "/attendance"
            and not db.query
            and not db.fragment,
            "database identity " + name,
        )
        require(values["APP_ENV"] == "production" and service["read_only"], "production process")
        if role != "backup":
            require(values["APP_PROCESS"] == role, "process identity")
    for name, parent in (("migrate", "provision"), ("grants", "migrate"), ("api", "grants")):
        require(
            services[name]["depends_on"][parent]["condition"] == "service_completed_successfully",
            "migration order",
        )
    require(
        services["api"]["command"][0] == "uvicorn"
        and "/health/ready" in str(services["api"]["healthcheck"]["test"]),
        "API readiness",
    )
    require(
        not set(services["web"]["networks"]) & set(services["postgres"]["networks"]),
        "web database reachability",
    )
    require(services["database-restore"]["profiles"] == ["restore"], "restore profile")


def review(record, revision, mobile):
    jobs = record.get("jobs", {})
    require(
        record.get("api") == revision
        and record.get("mobile") == mobile
        and record.get("ref") == "refs/heads/main"
        and set(jobs) == {"backend", "frontend", "security", "mobile", "recovery", "staging"}
        and all(job["result"] == "success" for job in jobs.values()),
        "CI receipt mismatch",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "initialize", "release"])
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--ci-receipt", type=Path)
    parser.add_argument("--approved-revision")
    args = parser.parse_args()
    path = args.env_file.absolute()
    env = read_env(path)
    credentials(env)
    validate("release" if args.mode == "release" else "primary", env, ROOT)
    cmd = compose(path)
    model = json.loads(run(cmd + ["--profile", "*", "config", "--format", "json"]))
    inspect_graph(model, env)
    if args.mode == "check":
        print("Production configuration passed offline checks. No services started.")
        return
    revision = run(["git", "rev-parse", "HEAD"]).decode().strip()
    require(
        args.approved_revision == revision and args.ci_receipt, "approved revision and CI required"
    )
    require(not run(["git", "status", "--porcelain", "--ignore-submodules=none"]), "dirty checkout")
    mobile = run(["git", "rev-parse", "HEAD:mobile"]).decode().strip()
    review(json.loads(args.ci_receipt.read_bytes()), revision, mobile)
    print("Building approved revision and validating runtime settings", flush=True)
    run(cmd + ["--profile", "restore", "build"])
    volume = env["PRODUCTION_DB_VOLUME"]
    docker = ["docker", "--context", "default", "volume"]
    if args.mode == "initialize":
        require(
            volume not in run(docker + ["ls", "-q"]).decode().splitlines(),
            "initialize only accepts a new volume",
        )
        require(not run(cmd + ["ps", "--all", "-q"]).strip(), "project already exists")
        run(docker + ["create", volume])
    else:
        run(docker + ["inspect", volume])
    for service in ("api", "migrate", "service-monitor", "sos-worker"):
        run(
            cmd
            + [
                "run",
                "--rm",
                "--no-deps",
                "-T",
                "--entrypoint",
                "python",
                service,
                "-c",
                "from app.core.config import get_settings; get_settings()",
            ]
        )
    if args.mode == "initialize":
        run(cmd + ["up", "--no-build", "-d", "--wait", "--wait-timeout", "300", "postgres"])
        for job in ("provision", "migrate", "grants"):
            run(cmd + ["run", "--rm", "--no-deps", "-T", job])
        run(cmd + ["exec", "-T", "-u", "postgres", "postgres", "sh", "/opt/receipt.sh", "slot"])
        print("Primary initialized. Configure the second host before release.")
        return
    run(cmd + ["up", "--no-build", "-d", "--wait", "--wait-timeout", "900"])
    run(cmd + ["exec", "-T", "api", "curl", "-fsS", "http://127.0.0.1:8000/health/ready"])
    print("Compose is ready. Verify public TLS and tenant smoke tests before routing traffic.")


if __name__ == "__main__":
    try:
        main()
    except Blocked as exc:
        sys.exit(f"Production blocked: {exc}")
    except (ValueError, OSError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        sys.exit("Production blocked. Verify protected inputs, certificates and backup evidence.")
