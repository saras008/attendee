"""Inspect only a synthetic Compose rendering. Do not contact a Docker daemon."""
import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "smart-attendance-staging"


def check(ok, reason):
    if not ok:
        raise SystemExit(f"Staging isolation check failed: {reason}")


def inspect(model):
    check(model["name"] == PROJECT, "project name")
    services = model["services"]
    check(set(services) == {"staging-api", "staging-db", "staging-cache", "staging-edge"}, "services")
    check(model["networks"]["private"]["internal"], "private network")
    for group in ("networks", "volumes"):
        for name, resource in model[group].items():
            check(not resource.get("external") and resource["name"] == f"{PROJECT}_{name}", group)
    for name, service in services.items():
        edge = name == "staging-edge"
        check(not service.get("container_name") and not service.get("network_mode"), "no shared containers")
        check(set(service["networks"]) == ({"private", "ingress"} if edge else {"private"}), "network")
        ports = service.get("ports", [])
        check([(p["host_ip"], str(p["published"])) for p in ports] ==
              ([("127.0.0.1", "18080")] if edge else []), "loopback only")
        for volume in service.get("volumes", []):
            check(volume["type"] == "volume" and volume["source"] in model["volumes"], "no bind mounts")
    api = services["staging-api"]
    env = api["environment"]
    db, cache = (urlsplit(env[k]) for k in ("DATABASE_URL", "REDIS_URL"))
    check((env["APP_ENV"], db.hostname, db.path, cache.hostname) ==
          ("staging", "staging-db", "/attendance_staging", "staging-cache"), "API dependencies")
    check(db.password == services["staging-db"]["environment"]["POSTGRES_PASSWORD"], "DB binding")
    check(cache.password == services["staging-cache"]["environment"]["REDISCLI_AUTH"], "Redis binding")
    values = {db.password, cache.password, env["SECRET_KEY"], env["BOOTSTRAP_ADMIN_PASSWORD"]}
    check(len(values) == 4 and all(v and len(v) >= 32 for v in values), "credential separation")
    check(env.get("BOOTSTRAP_ADMIN_EMAIL") == "admin@mobile-staging.example.org", "synthetic admin")
    check(all(env.get(k) == "false" for k in ("DEVICE_NOTIFICATIONS_ENABLED", "BIOMETRIC_ENABLED",
                                             "ATTENDANCE_EVIDENCE_ENABLED")), "external or sensitive features")
    check(env["ATTENDANCE_EVIDENCE_STORAGE_BACKEND"] == "local" and
          any(v["source"] == "staging_photos" and v["target"] == env["ATTENDANCE_EVIDENCE_LOCAL_DIR"]
              for v in api["volumes"]), "photo volume")
    check(not any(k.startswith(("FIREBASE_", "AWS_", "ATTENDANCE_EVIDENCE_S3_")) for k in env),
          "external credentials")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--startup", action="store_true", help="Validate API settings with project dependencies")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        env = {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "XDG_CONFIG_HOME": directory}
        subprocess.run(["scripts/staging.sh", "init"], cwd=ROOT, env=env, check=True)
        config = Path(directory, "smart-attendance", "staging.env")
        check(config.stat().st_mode & 0o777 == 0o600, "file mode")
        result = subprocess.run(["docker", "compose", "--env-file", str(config), "-f",
                                 "docker-compose.mobile-staging.yml", "config", "--format", "json"],
                                cwd=ROOT, env=env, capture_output=True, check=False)
        check(result.returncode == 0, "render")
        model = json.loads(result.stdout)
        inspect(model)
        if args.startup:
            from staging_startup import check_startup

            check_startup(model["services"]["staging-api"]["environment"])
    print("Mobile staging isolation checks passed")
