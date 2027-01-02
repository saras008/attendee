"""Offline, synthetic .env only. Never start services against a developer volume."""

import base64
import json
import os
import runpy
import secrets
import shutil
import ssl
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def encode(data):
    return base64.b64encode(data).decode()


@pytest.mark.skipif(not shutil.which("docker"), reason="Docker CLI required")
@pytest.mark.parametrize("node", ["primary", "secondary"])
@pytest.mark.parametrize("edge", [False, True])
@pytest.mark.parametrize("profile", ["standard", "large", "pooled"])
def test_cluster(tmp_path, node, monkeypatch, edge, profile):
    from app.core.config import Settings

    check = runpy.run_path(str(ROOT / "docker/cluster-check.py"))["check"]
    revision = "1" * 40
    ci = {
        "api": revision,
        "mobile": "2" * 40,
        "ref": "refs/heads/main",
        "jobs": {
            job: {"result": "success"}
            for job in ["backend", "frontend", "mobile", "security", "recovery", "staging"]
        },
    }
    template = (ROOT / f"docker/cluster-{node}.env.example").read_text()
    env = {
        key: val or secrets.token_hex(24)
        for key, val in (line.split("=", 1) for line in template.splitlines() if "=" in line)
    }
    env.update(
        PRIMARY_BIND_IP="10.1.2.3",
        REPLICA_BIND_IP="10.1.2.4",
        CLUSTER_RELEASE=revision,
        CI_RECEIPT_B64=encode(json.dumps(ci).encode()),
        APP_URL="https://pilot.attendance.test",
        ATTENDANCE_EVIDENCE_S3_ENDPOINT_URL="https://storage.attendance.test",
        DB_TLS_CA_B64=encode(
            ssl.DER_cert_to_PEM_cert(
                ssl.create_default_context().get_ca_certs(binary_form=True)[0]
            ).encode()
        ),
        STORAGE_SECRET_KEY=encode(secrets.token_bytes(32)),
    )
    primary = node == "primary"
    bind = env["PRIMARY_BIND_IP" if primary else "REPLICA_BIND_IP"]
    if profile != "standard":
        env["COMPOSE_FILE"] += ":docker-compose.cluster-32cpu128gb.yml"
        if primary:
            env["COMPOSE_FILE"] += ":docker-compose.cluster-32cpu128gb-primary.yml"
        env.update(
            API_WORKERS="8",
            DB_POOL_SIZE="4",
            DB_RECEIPT_POOL_SIZE="1",
            DASHBOARD_CACHE_TTL_SECONDS="2",
        )
    if profile == "pooled":
        env["COMPOSE_FILE"] += ":docker-compose.cluster-pgbouncer.yml"
        env.update(
            PGBOUNCER_TLS_CERT_B64=encode(secrets.token_bytes(32)),
            PGBOUNCER_TLS_KEY_B64=encode(secrets.token_bytes(32)),
        )
    if edge:
        env["COMPOSE_FILE"] += ":docker-compose.cluster-nginx.yml"
        env.update(NGINX_BIND_IP=bind, API_URL="https://api.attendance.test")
    if primary:
        env.update(
            DATABASE_BACKUP_KEY=encode(secrets.token_bytes(32)),
            BOOTSTRAP_ADMIN_EMAIL="operator@attendance.test",
        )
    if edge:
        env["CLIENT_PORTAL_ENABLED"] = "true"
        env["CLIENT_PORTAL_PILOT_IDS"] = '["00000000-0000-4000-8000-000000000001"]'
        env["CLIENT_DOCUMENTS_ENABLED"] = "true"
    for file in ROOT.glob("docker-compose.cluster*.yml"):
        shutil.copy(file, tmp_path)
    (tmp_path / ".env").write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    revisions = (revision, ci["mobile"])
    result = subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        check=False,
        cwd=tmp_path,
        capture_output=True,
        env={k: os.environ[k] for k in ("HOME", "PATH")},
    )
    assert result.returncode == 0, result.stderr
    model = json.loads(result.stdout)
    services = model["services"]
    gate = services["preflight"]["environment"]
    check(gate, revisions)
    for setting in ("CLIENT_PORTAL_ENABLED", "CLIENT_PORTAL_PILOT_IDS", "CLIENT_DOCUMENTS_ENABLED"):
        assert services["api"]["environment"][setting] == env[setting]
        if primary:
            assert services["driver-transfers"]["environment"][setting] == env[setting]
    assert services["api"]["environment"]["DRIVER_OUTSOURCING_PILOT_IDS"] == "[]"
    assert services["api"]["environment"]["CLIENT_COMPLAINTS_ENABLED"] == "false"
    assert services["api"]["command"][-2:] == ["--workers", env["API_WORKERS"]]
    assert (
        services["redis"]["environment"]["DASHBOARD_CACHE_TTL_SECONDS"]
        == env["DASHBOARD_CACHE_TTL_SECONDS"]
    )
    assert ("pgbouncer" in services) == (profile == "pooled")
    if profile == "pooled":
        proxy = services["pgbouncer"]
        assert not proxy.get("ports") and proxy["read_only"]
        assert services["api"]["depends_on"]["pgbouncer"]["condition"] == "service_healthy"
        assert (
            gate["CLUSTER_PGBOUNCER"] == services["api"]["environment"]["CLUSTER_PGBOUNCER"] == "1"
        )
        assert env["PGBOUNCER_TLS_KEY_B64"] not in str(services["api"])
    if profile != "standard":
        for name in ("api", "redis", "postgres", "preflight"):
            assert services[name]["environment"]["CLUSTER_CAPACITY_PROFILE"] == "32cpu128gb"
        assert int(services["postgres"]["shm_size"]) == 2 * 1024**3
        for name, cpu, memory in (
            ("api", 10, 24),
            ("web", 2, 8),
            ("postgres", 12, 48),
            ("redis", 2, 14),
        ):
            assert float(services[name]["cpus"]) == cpu
            assert int(services[name]["mem_limit"]) == memory * 1024**3
        if primary:
            assert all(
                "mem_limit" in services[k] for k in ("cleanup", "reports-worker", "database-backup")
            )
            assert sum(float(v.get("cpus", 0)) for v in services.values()) <= 31
            assert sum(int(v.get("mem_limit", 0)) for v in services.values()) <= 110 * 1024**3
    else:
        with pytest.raises(SystemExit):
            check({**gate, "CLUSTER_PGBOUNCER": "1"}, revisions)
    for key in (
        "API_WORKERS",
        "DB_POOL_SIZE",
        "DB_MAX_OVERFLOW",
        "DB_RECEIPT_POOL_SIZE",
        "DB_POOL_TIMEOUT_SECONDS",
        "DB_POOL_PING_IDLE_MS",
        "DASHBOARD_CACHE_TTL_SECONDS",
    ):
        assert gate[key] == services["api"]["environment"][key]
    check({**gate, "API_WORKERS": "4", "DB_POOL_SIZE": "6"}, revisions)
    for changes in (
        {"API_WORKERS": "0"},
        {"API_WORKERS": "4" if profile == "standard" else "9"},
        {"DB_POOL_SIZE": "0"},
        {"DASHBOARD_CACHE_TTL_SECONDS": "6"},
        {"DB_POOL_PING_IDLE_MS": "1001"},
        {"DB_POOL_PING_IDLE_MS": "-1"},
        {"DB_MAX_OVERFLOW": "-1"},
    ):
        with pytest.raises(SystemExit):
            check({**gate, **changes}, revisions)
    for key, value in {
        "CLUSTER_NODE": "wrong",
        "PRIMARY_BIND_IP": "0.0.0.0",
        "CLUSTER_RELEASE": "3" * 40,
        "REDIS_PASSWORD": env["SECRET_KEY"],
        "CI_RECEIPT_B64": encode(b"{}"),
    }.items():
        with pytest.raises((SystemExit, KeyError)):
            check({**gate, key: value}, revisions)
    assert ("migrate" in services) == primary
    assert ("grants" in services) == primary
    if not primary:
        assert set(services) - {"nginx", "pgbouncer"} == {
            "api",
            "web",
            "preflight",
            "postgres",
            "redis",
        }
        assert "POSTGRES_PASSWORD" not in gate
        verify_promotion(tmp_path, env, model, revisions)
    assert not services["api"].get("ports")
    if edge:
        assert not services["web"].get("ports")
        proxy = services["nginx"]
        assert {(p["host_ip"], p["target"]) for p in proxy["ports"]} == {
            (bind, port) for port in (80, 443, 8080)
        }
        assert all(v["read_only"] for v in proxy["volumes"])
        assert proxy["environment"]["API_URL"] == env["API_URL"]
        assert set(proxy["networks"]) == {"ingress"}
    else:
        assert "nginx" not in services
        assert services["web"]["ports"][0]["host_ip"] == bind
    for name, service in services.items():
        settings = service["environment"]
        if settings.get("APP_PROCESS"):
            with monkeypatch.context() as patch:
                patch.setattr(os, "environ", settings.copy())
                Settings(_env_file=None)
        if name not in {"preflight", "provision", "postgres", "grants"} and primary:
            assert env["POSTGRES_PASSWORD"] not in str(settings)


def test_clean_checkout(tmp_path):
    checkout = runpy.run_path(str(ROOT / "docker/cluster-check.py"))["checkout"]

    def git(*args):
        return subprocess.check_output(
            ["git", *args],
            cwd=tmp_path,
            text=True,
            env={"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GIT_CONFIG_NOSYSTEM": "1"},
        ).strip()

    git("init", "-q")
    mobile = "2" * 40
    git("update-index", "--add", "--cacheinfo", f"160000,{mobile},mobile")
    (tmp_path / "mobile").mkdir()
    git("-c", "user.name=CI", "-c", "user.email=ci@attendance.test", "commit", "-qm", "fixture")
    assert checkout(tmp_path) == (git("rev-parse", "HEAD"), mobile)
    (tmp_path / "unexpected.py").touch()
    with pytest.raises(SystemExit, match="dirty"):
        checkout(tmp_path)


def verify_promotion(tmp_path, env, current, revisions):
    compare = runpy.run_path(str(ROOT / "scripts/check_cluster_promotion.py"))["compare"]
    candidate = env.copy()
    for line in (ROOT / "docker/cluster-primary.env.example").read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            candidate.setdefault(key, value or secrets.token_hex(24))
    candidate.update(
        COMPOSE_FILE="docker-compose.cluster.yml:docker-compose.cluster-primary.yml:docker-compose.cluster-promoted.yml",
        CLUSTER_NODE="primary",
        PRIMARY_BIND_IP=env["REPLICA_BIND_IP"],
        REPLICA_BIND_IP=env["PRIMARY_BIND_IP"],
        PROMOTED_POSTGRES_VOLUME=current["volumes"]["postgres_data"]["name"],
        PROMOTED_REDIS_VOLUME=current["volumes"]["redis_data"]["name"],
        DATABASE_BACKUP_KEY=encode(secrets.token_bytes(32)),
        BOOTSTRAP_ADMIN_EMAIL="operator@attendance.test",
    )
    if "32cpu128gb" in env["COMPOSE_FILE"]:
        candidate["COMPOSE_FILE"] += (
            ":docker-compose.cluster-32cpu128gb.yml:docker-compose.cluster-32cpu128gb-primary.yml"
        )
    if "pgbouncer" in current["services"]:
        candidate["COMPOSE_FILE"] += ":docker-compose.cluster-pgbouncer.yml"
    if "nginx" in current["services"]:
        candidate["COMPOSE_FILE"] += ":docker-compose.cluster-nginx.yml"
    file = tmp_path / "candidate.env"
    file.write_text("".join(f"{k}={v}\n" for k, v in candidate.items()))
    target = json.loads(
        subprocess.check_output(
            ["docker", "compose", "--env-file", str(file), "config", "--format", "json"],
            cwd=tmp_path,
            env={k: os.environ[k] for k in ("HOME", "PATH")},
        )
    )
    runpy.run_path(str(ROOT / "docker/cluster-check.py"))["check"](
        target["services"]["preflight"]["environment"], revisions
    )
    compare(current, target)
    if "32cpu128gb" in env["COMPOSE_FILE"]:
        for service, key in (("redis", "CLUSTER_CAPACITY_PROFILE"), ("api", "CLUSTER_PGBOUNCER")):
            settings = target["services"][service]["environment"]
            with pytest.MonkeyPatch.context() as patch:
                patch.setitem(settings, key, "invalid")
                with pytest.raises(SystemExit):
                    compare(current, target)
        with pytest.MonkeyPatch.context() as patch:
            patch.delitem(target["services"]["reports-worker"], "mem_limit")
            with pytest.raises(SystemExit):
                compare(current, target)
    for mapping, key in (
        (target, "name"),
        (target["volumes"]["postgres_data"], "name"),
        (target["volumes"]["redis_data"], "name"),
        (target["services"]["postgres"]["environment"], "PGDATA"),
        (target["services"]["api"]["environment"], "SECRET_KEY"),
        (target["services"]["preflight"]["environment"], "PRIMARY_BIND_IP"),
    ):
        previous = mapping[key]
        mapping[key] = "changed"
        with pytest.raises(SystemExit):
            compare(current, target)
        mapping[key] = previous
