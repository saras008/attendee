"""Validate the standalone staging compose model without creating services or printing it."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "https://staging.attendance.test"


def require(condition, category):
    if not condition:
        raise SystemExit(f"Staging isolation check failed ({category})")


def inspect_model(model):
    require(model["name"] == "attendance-dashboard-staging", "project")
    services = model["services"]
    require(set(services) == {"stage-api", "stage-db", "stage-cache", "stage-web", "stage-replica"}, "services")
    for name, service in services.items():
        require(not service.get("container_name") and not service.get("env_file"), "service identity")
        expected = {"private", "ingress"} if name == "stage-web" else {"private"}
        require(not service.get("network_mode") and set(service["networks"]) == expected, "network")
        require(all(v["type"] == "volume" for v in service.get("volumes", [])), "mounts")
        if name != "stage-web":
            require(not service.get("ports"), "published internal port")
    require(model["networks"]["private"].get("internal"), "private network")
    for group in ("networks", "volumes"):
        for resource in model[group].values():
            require(not resource.get("external") and resource["name"].startswith("attendance-dashboard-staging_"), group)
    api = services["stage-api"]["environment"]
    require(api["APP_PROCESS"] == "dashboard_staging", "isolated staging process")
    require(api["RECEIPT_STANDBY"] == "stage_receipts", "receipt slot")
    require("stage-replica" in services["stage-api"]["depends_on"], "replica health")
    require(services["stage-replica"]["environment"]["PGPASSWORD"] ==
            services["stage-db"]["environment"]["POSTGRES_PASSWORD"], "replica credential")
    web = services["stage-web"]["environment"]
    db = urlsplit(api["DATABASE_URL"])
    cache = urlsplit(api["REDIS_URL"])
    require(db.hostname == "stage-db" and db.path == "/attendance_staging", "database")
    require(cache.hostname == "stage-cache", "cache")
    require(api["APP_ENV"] == "production" and api["ATTENDANCE_EVIDENCE_STORAGE_BACKEND"] == "local",
            "storage and runtime")
    require(web["BACKEND_ORIGIN"] == "http://stage-api:8000" and web["BACKEND_BASE_PATH"] == "/api/v1", "BFF")
    require(web["NEXT_PUBLIC_APP_URL"] == api["CORS_ORIGINS"] == api["WEB_MFA_ORIGIN"] == ORIGIN, "origin")
    require(web["DEVICE_WEB_BFF_KEY"] == api["DEVICE_WEB_BFF_KEY"], "BFF credential")
    values = [api["DEVICE_WEB_BFF_KEY"], api["SECRET_KEY"], api["BOOTSTRAP_ADMIN_PASSWORD"],
              db.password, cache.password]
    require(len(set(values)) == len(values) and all(v and len(v) >= 32 for v in values), "credentials")
    require(web["COOKIE_SECURE"] == "true" and api["WEB_MFA_ENABLED"] == "true", "session")
    require([p["host_ip"] for p in services["stage-web"]["ports"]] == ["127.0.0.1"], "web port")


def main():
    with TemporaryDirectory() as tmp:
        path = Path(tmp, "staging.env")
        subprocess.run([sys.executable, "scripts/staging-config.py", path], cwd=ROOT, check=True)
        require(path.stat().st_mode & 0o777 == 0o600, "credential file mode")
        result = subprocess.run(
            ["docker", "compose", "--env-file", path, "-f", "docker-compose.dashboard-staging.yml",
             "config", "--format", "json"], env={"HOME": os.environ["HOME"], "PATH": os.environ["PATH"]},
            cwd=ROOT, capture_output=True,
        )
        require(result.returncode == 0, "render")
        inspect_model(json.loads(result.stdout))
    print("Staging isolation checks passed")


if __name__ == "__main__":
    main()
