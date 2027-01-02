"""No daemon operations. Only Compose config with generated inputs in a temporary directory."""

import asyncio
import base64
import json
import os
import secrets
import shutil
from unittest.mock import AsyncMock

import pytest

from app.backups import database_worker, vault
from scripts import production_compose as release


def synthetic():
    env = {
        "APP_ENV": "production",
        "APP_URL": "https://attendance.synthetic.internal",
        "ACME_EMAIL": "ops@synthetic.internal",
        "BOOTSTRAP_ADMIN_EMAIL": "operator@synthetic.internal",
        "MONITOR_TLS_HOST": "attendance.synthetic.internal",
        "SELFIE_RETENTION_POLICY": "not_configured",
        "PRODUCTION_DB_VOLUME": "synthetic_volume",
        "PRIMARY_BIND_IP": "10.24.1.2",
        "REPLICA_BIND_IP": "10.24.1.3",
        "RECEIPT_STANDBY": "receipt_fixture",
        "PRIMARY_SECRET_DIR": "/private/fixture",
        "ALERT_RECEIVER": "https://alerts.synthetic.internal",
        "ALERT_TOKEN_FILE": "/private/fixture/token",
        "STORAGE_SECRET_KEY": base64.b64encode(os.urandom(32)).decode(),
    }
    for key in (
        "POSTGRES_PASSWORD",
        "REDIS_PASSWORD",
        "SECRET_KEY",
        "DEVICE_WEB_BFF_KEY",
        "BOOTSTRAP_ADMIN_PASSWORD",
        *(f"ATTENDANCE_{r}_PASSWORD" for r in release.ROLES),
    ):
        env[key] = secrets.token_hex(24)
    return env


@pytest.mark.parametrize("problem", ["duplicate", "short", "url", "volume", "remote"])
def test_reject_insecure_inputs(problem):
    env = synthetic()
    release.credentials(env)
    if problem == "duplicate":
        env["ATTENDANCE_API_PASSWORD"] = env["POSTGRES_PASSWORD"]
    elif problem == "short":
        env["ATTENDANCE_WORKER_PASSWORD"] = "password"
    elif problem == "url":
        env["APP_URL"] = "http://attendance.synthetic.internal"
    elif problem == "volume":
        env["PRODUCTION_DB_VOLUME"] = "smart-attendance_postgres_recovered_data"
    else:
        env["DOCKER_HOST"] = "tcp://other"
    with pytest.raises(release.Blocked):
        release.credentials(env)


@pytest.mark.parametrize(
    "host",
    [
        "10.23.1.1",
        "portal.localhost",
        "portal..internal",
        "portal.example.org",
        "portal.synthetic.internal?",
    ],
)
def test_invalid_passkey_origin(host):
    env = dict(synthetic(), APP_URL="https://" + host, MONITOR_TLS_HOST=host)
    with pytest.raises(release.Blocked, match="HTTPS origin"):
        release.credentials(env)


def test_invalid_bootstrap_email():
    with pytest.raises(release.Blocked, match="BOOTSTRAP_ADMIN_EMAIL"):
        release.credentials(dict(synthetic(), BOOTSTRAP_ADMIN_EMAIL="admin@example.com"))


def test_review_gates():
    record = {
        "api": "a",
        "mobile": "b",
        "ref": "refs/heads/main",
        "jobs": {
            k: {"result": "success"}
            for k in ("security", "backend", "mobile", "frontend", "staging", "recovery")
        },
    }
    release.review(record, "a", "b")
    with pytest.raises(release.Blocked):
        release.review(record, "old", "b")
    record["jobs"]["security"]["result"] = "failure"
    with pytest.raises(release.Blocked):
        release.review(record, "a", "b")


@pytest.mark.skipif(
    not shutil.which("docker") or not (release.ROOT / release.OVERLAYS[0]).exists(),
    reason="Requires Compose plugin and repository checkout",
)
def test_effective_production_graph(tmp_path, monkeypatch):
    for name in release.OVERLAYS:
        shutil.copy(release.ROOT / name, tmp_path / name)
    monkeypatch.setattr(release, "ROOT", tmp_path)
    env = synthetic()
    values = tmp_path / "production.env"
    values.write_text("".join(f"{k}={v}\n" for k, v in env.items()))
    (tmp_path / ".env").write_text("DANGEROUS_FIXTURE=leak\n")
    private = tmp_path / "storage/database-backup"
    private.mkdir(parents=True)
    (private / ".env").write_text("DATABASE_BACKUP_KEY=synthetic\n")
    (private / ".env.receipts").write_text("CUTOVER_PUBLIC_KEY=synthetic\n")
    graph = json.loads(
        release.run(release.compose(values) + ["--profile", "*", "config", "--format", "json"])
    )
    release.inspect_graph(graph, env)
    for name, service in graph["services"].items():
        config = service.get("environment", {})
        assert "DANGEROUS_FIXTURE" not in config
        if name != "database-restore":
            assert "CUTOVER_PUBLIC_KEY" not in config
        if name not in ("database-restore", "database-backup", "api"):
            assert "DATABASE_BACKUP_KEY" not in config
    graph["services"]["api"]["ports"] = [{"published": 8000}]
    with pytest.raises(release.Blocked):
        release.inspect_graph(graph, env)


def test_periodic_worker_cannot_restore(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setattr(vault, "ROOT", tmp_path)
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+asyncpg://attendance_backup:test@postgres/attendance"
    )
    execute = AsyncMock()
    monkeypatch.setattr(database_worker, "execute", execute)
    vault.write_state("job", {"kind": "Restore", "authorization": {"expires": 10**11}})
    asyncio.run(database_worker.tick())
    execute.assert_not_called()
    assert vault.read_state("job")["kind"] == "Restore"
    with pytest.raises(vault.Problem):
        asyncio.run(database_worker.restore_once())
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://attendance:test@postgres/attendance")
    with pytest.raises(vault.Problem):
        asyncio.run(database_worker.tick())
    monkeypatch.setenv("ATTENDANCE_BACKUP_PASSWORD", "other")
    assert database_worker.pg_env(backup=True)["PGUSER"] == "attendance_backup"


def test_production_preflight_offline(tmp_path, monkeypatch, capsys):
    import subprocess
    import sys

    if not shutil.which("docker") or not (release.ROOT / release.OVERLAYS[0]).exists():
        pytest.skip("Requires Compose plugin and repository checkout")
    for name in release.OVERLAYS:
        shutil.copy(release.ROOT / name, tmp_path / name)
    monkeypatch.setattr(release, "ROOT", tmp_path)
    env = synthetic()
    folder = tmp_path / "tls"
    folder.mkdir(mode=0o700)
    env["PRIMARY_SECRET_DIR"] = str(folder)
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "3",
            "-subj",
            "/CN=fixture",
            "-addext",
            "subjectAltName=IP:10.24.1.2",
            "-out",
            str(folder / "server.crt"),
            "-keyout",
            str(folder / "server.key"),
        ],
        check=True,
        capture_output=True,
    )
    (folder / "server.key").chmod(0o600)
    shutil.copy(folder / "server.crt", folder / "standby-ca.crt")

    def private(path, data):
        path.write_text(data)
        path.chmod(0o600)
        return str(path)

    env["ALERT_TOKEN_FILE"] = private(tmp_path / "token", secrets.token_hex(32))
    worker = tmp_path / "storage/database-backup"
    worker.mkdir(parents=True)
    private(worker / ".env", "DATABASE_BACKUP_KEY=" + base64.b64encode(os.urandom(32)).decode())
    private(
        worker / ".env.receipts",
        "CUTOVER_PUBLIC_KEY="
        + base64.b64encode(os.urandom(32)).decode()
        + "\nRECEIPT_STANDBY_DSN=postgresql://attendance_backup:"
        + env["ATTENDANCE_BACKUP_PASSWORD"]
        + "@10.24.1.3:5432/attendance?sslmode=verify-full&sslrootcert=/run/standby-ca.crt",
    )
    envfile = private(tmp_path / "primary.env", "".join(f"{k}={v}\n" for k, v in env.items()))
    monkeypatch.setattr(sys, "argv", ["production_compose", "check", "--env-file", envfile])
    release.main()
    output = capsys.readouterr()
    assert "No services started" in output.out
    assert env["POSTGRES_PASSWORD"] not in output.out + output.err
    original = release.run

    def drift(command):
        graph = json.loads(original(command))
        graph["services"]["database-restore"]["environment"]["DATABASE_BACKUP_KEY"] = (
            secrets.token_urlsafe(32)
        )
        return json.dumps(graph).encode()

    with monkeypatch.context() as patch:
        patch.setattr(release, "run", drift)
        with pytest.raises(release.Blocked, match="backup key mismatch"):
            release.main()
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "production_compose",
            "release",
            "--env-file",
            envfile,
            "--expected-origin",
            env["APP_URL"],
        ],
    )
    with pytest.raises((OSError, ValueError)):
        release.main()
