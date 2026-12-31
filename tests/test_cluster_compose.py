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
def test_cluster(tmp_path, node, monkeypatch, edge):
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
    if edge:
        env["COMPOSE_FILE"] += ":docker-compose.cluster-caddy.yml"
        env.update(CADDY_BIND_IP=bind, API_URL="https://api.attendance.test")
    if primary:
        env.update(
            DATABASE_BACKUP_KEY=encode(secrets.token_bytes(32)),
            BOOTSTRAP_ADMIN_EMAIL="operator@attendance.test",
        )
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
        assert set(services) - {"caddy"} == {"api", "web", "preflight", "postgres", "redis"}
        assert "POSTGRES_PASSWORD" not in gate
        verify_promotion(tmp_path, env, model, revisions)
    assert not services["api"].get("ports")
    if edge:
        assert not services["web"].get("ports")
        proxy = services["caddy"]
        assert {(p["host_ip"], p["target"]) for p in proxy["ports"]} == {
            (bind, port) for port in (80, 443, 8080)
        }
        assert all(v["read_only"] for v in proxy["volumes"])
        assert proxy["environment"]["API_URL"] == env["API_URL"]
        assert set(proxy["networks"]) == {"ingress"}
    else:
        assert "caddy" not in services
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
    if "caddy" in current["services"]:
        candidate["COMPOSE_FILE"] += ":docker-compose.cluster-caddy.yml"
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
