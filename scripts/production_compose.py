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
    from .check_receipt_stack import evidence_json, read_env, validate
else:
    from check_receipt_stack import evidence_json, read_env, validate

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
    host = env["MONITOR_TLS_HOST"]
    labels = host.split(".")
    require(
        env["APP_URL"] == f"https://{host}"
        and len(host) <= 253
        and len(labels) >= 2
        and not labels[-1].isdigit()
        and labels[-1] not in ("localhost", "local", "invalid", "test")
        and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label) for label in labels)
        and ".".join(labels[-2:]) not in {"example.com", "example.org", "example.net"},
        "public HTTPS origin",
    )
    email = env.get("BOOTSTRAP_ADMIN_EMAIL", "")
    require(
        re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        and not email.lower().endswith("@example.com"),
        "BOOTSTRAP_ADMIN_EMAIL",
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


def inspect_login(services, env):
    origin = env["APP_URL"]
    api = services["api"]["environment"]
    web = services["web"]["environment"]
    build = services["web"]["build"]["args"]
    bootstrap = services["migrate"]["environment"]
    require(
        api.get("WEB_MFA_ENABLED") == "true"
        and not api.get("WEB_MFA_EXTRA_ORIGIN")
        and api.get("WEB_MFA_ORIGIN") == api.get("CORS_ORIGINS") == origin
        and web.get("APP_URL") == web.get("NEXT_PUBLIC_APP_URL") == origin
        and build.get("NEXT_PUBLIC_APP_URL")
        == services["nginx"]["environment"].get("APP_URL")
        == origin,
        "MFA origin across web, build, API and edge",
    )
    require(
        web.get("COOKIE_SECURE") == "true"
        and web.get("COOKIE_SAME_SITE") in {"lax", "strict"}
        and web.get("DEVICE_WEB_BFF_KEY")
        == api.get("DEVICE_WEB_BFF_KEY")
        == env["DEVICE_WEB_BFF_KEY"]
        and web.get("BACKEND_ORIGIN") == "http://api:8000"
        and web.get("BACKEND_BASE_PATH") == "/api/v1",
        "private web login path",
    )
    require(
        bootstrap.get("BOOTSTRAP_ADMIN_EMAIL") == env["BOOTSTRAP_ADMIN_EMAIL"]
        and bootstrap.get("BOOTSTRAP_ADMIN_PASSWORD") == env["BOOTSTRAP_ADMIN_PASSWORD"],
        "bootstrap identity",
    )


def inspect_restore(services, env):
    restore = services["database-restore"]
    values = restore["environment"]
    require(
        restore.get("profiles") == ["restore"]
        and restore.get("command") == ["--restore-once"]
        and restore.get("restart") == "no"
        and restore.get("read_only") is True
        and values.get("APP_ENV") == "production"
        and values.get("RECEIPT_STANDBY") == env["RECEIPT_STANDBY"]
        and values.get("ATTENDANCE_BACKUP_PASSWORD") == env["ATTENDANCE_BACKUP_PASSWORD"]
        and values.get("DATABASE_URL")
        == f"postgresql+asyncpg://attendance:{env['POSTGRES_PASSWORD']}@postgres:5432/attendance",
        "isolated restore identity",
    )
    mounts = [m for m in restore["volumes"] if m["target"] == "/run/standby-ca.crt"]
    require(
        len(mounts) == 1
        and mounts[0].get("type") == "bind"
        and mounts[0].get("read_only") is True
        and mounts[0].get("source") == str(Path(env["PRIMARY_SECRET_DIR"]) / "standby-ca.crt"),
        "restore standby CA",
    )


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
        elif name == "nginx":
            require(sorted(str(p["published"]) for p in ports) == ["443", "80"], "TLS edge")
        else:
            require(not ports, "unexpected host port")
        values = service.get("environment", {})
        if name not in ("postgres", "provision", "grants", "database-restore"):
            require(env["POSTGRES_PASSWORD"] not in json.dumps(service), "admin credential leak")
        if name != "database-restore":
            require(
                not {"CUTOVER_PUBLIC_KEY", "RECEIPT_STANDBY_DSN"} & values.keys(),
                "restore settings leak",
            )
        if name not in {"api", "database-backup", "database-restore"}:
            require("DATABASE_BACKUP_KEY" not in values, "backup credential leak")
        if name not in {"api", "web"}:
            require("DEVICE_WEB_BFF_KEY" not in values, "BFF credential leak")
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
    inspect_login(services, env)
    inspect_restore(services, env)


def mobile_revision(revision):
    mobile = run(["git", "rev-parse", f"{revision}:mobile"]).decode().strip()
    require(
        run(["git", "ls-tree", revision, "--", "mobile"]).decode().strip()
        == f"160000 commit {mobile}\tmobile",
        "mobile must be a submodule commit",
    )
    return mobile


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


SIGNERS = Path("/etc/attendance-release/allowed_signers")


def manual_payload(revision, mobile, origin):
    return (
        "attendance-release-v1\n"
        f"main={revision}\nmobile={mobile}\norigin={origin}\n"
        "verified=backend,frontend,mobile,security,recovery,staging\n"
    ).encode("ascii")


def check_signers():
    require(SIGNERS.is_file(), "missing trusted manual signers")
    for path in (SIGNERS.parent, SIGNERS):
        metadata = path.lstat()
        require(
            not path.is_symlink() and metadata.st_uid == 0 and not metadata.st_mode & 0o022,
            "manual signer policy must be protected by root",
        )


def verify_manual(signature, revision, mobile, origin):
    check_signers()
    require(signature.is_file() and not signature.is_symlink(), "missing manual signature")
    result = subprocess.run(
        [
            "ssh-keygen",
            "-Y",
            "verify",
            "-f",
            str(SIGNERS),
            "-I",
            "attendance-release",
            "-n",
            "attendance-production-v1",
            "-s",
            str(signature.absolute()),
        ],
        check=False,
        input=manual_payload(revision, mobile, origin),
        capture_output=True,
        timeout=15,
        env={k: os.environ[k] for k in ("HOME", "PATH")},
    )
    require(result.returncode == 0, "invalid manual signature, revision or origin")


def authorize(args):
    revision = run(["git", "rev-parse", "HEAD"]).decode().strip()
    require(args.approved_revision == revision, "approved revision required")
    require(not run(["git", "status", "--porcelain", "--ignore-submodules=none"]), "dirty checkout")
    mobile = mobile_revision(revision)
    if args.manual_signature:
        require(
            run(["git", "submodule", "status", "--", "mobile"]).startswith(f" {mobile} ".encode()),
            "initialize the pinned mobile submodule",
        )
        verify_manual(args.manual_signature, revision, mobile, args.expected_origin)
    else:
        require(args.ci_receipt, "CI receipt or manual signature required")
        review(evidence_json(args.ci_receipt), revision, mobile)


def runtime_probe(service):
    probe = "from app.core.config import get_settings; settings = get_settings()"
    if service == "migrate":
        probe += (
            "; from app.schemas.auth import LoginRequest"
            "\ntry:\n    LoginRequest(email=settings.bootstrap_admin_email, password=settings.bootstrap_admin_password)"
            "\nexcept ValueError:\n    raise SystemExit('Invalid bootstrap login') from None"
        )
    return probe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["check", "initialize", "release"])
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--expected-origin", help="Independently approved HTTPS origin")
    approval = parser.add_mutually_exclusive_group()
    approval.add_argument("--ci-receipt", type=Path)
    approval.add_argument(
        "--manual-signature", type=Path, help="Signed local verification approval"
    )
    parser.add_argument("--approved-revision")
    args = parser.parse_args()
    path = args.env_file.absolute()
    env = read_env(path)
    credentials(env)
    if args.mode != "check" or args.manual_signature:
        require(args.expected_origin, "independently approved origin required")
    if args.expected_origin is not None:
        require(env["APP_URL"] == args.expected_origin, "approved origin mismatch")
    normal, restore = validate("release" if args.mode == "release" else "primary", env, ROOT)
    cmd = compose(path)
    model = json.loads(run(cmd + ["--profile", "*", "config", "--format", "json"]))
    inspect_graph(model, env)
    for service in ("api", "database-backup", "database-restore"):
        actual = model["services"][service]["environment"]
        require(
            actual.get("DATABASE_BACKUP_KEY") == normal["DATABASE_BACKUP_KEY"],
            "backup key mismatch",
        )
    actual = model["services"]["database-restore"]["environment"]
    require(all(actual.get(k) == v for k, v in restore.items()), "standby settings mismatch")
    if args.mode != "check" or args.manual_signature:
        authorize(args)
    if args.mode == "check":
        print("Production configuration passed offline checks. No services started.")
        return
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
                runtime_probe(service),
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
