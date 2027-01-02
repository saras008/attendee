"""Offline engine policy plus an opt-in disposable two-hop TLS capacity test."""

import asyncio
import base64
import os
import secrets
import ssl
import subprocess
import time
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.cluster import request_connection

PROFILE = {"CLUSTER_CAPACITY_PROFILE": "32cpu128gb", "CLUSTER_PGBOUNCER": "1"}
ROOT = Path(__file__).resolve().parents[1]


def encode(data):
    return base64.b64encode(data).decode()


def settings(node):
    cert = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
    host = "postgres" if node == "primary" else "10.1.2.3"
    return SimpleNamespace(
        cluster_node=node,
        app_process="api",
        database_url=URL.create(
            "postgresql+asyncpg", "attendance_api", secrets.token_hex(24), host, 5432, "attendance"
        ),
        db_tls_ca_b64=encode(ssl.DER_cert_to_PEM_cert(cert).encode()),
    )


@pytest.mark.parametrize("node", ["primary", "secondary"])
def test_only_api_redirects_with_verified_tls(node):
    cfg = settings(node)
    direct = cfg.database_url
    assert request_connection(cfg, {})[0] == direct
    pooled, args = request_connection(cfg, PROFILE)
    assert cfg.database_url == direct
    assert pooled == direct.set(host="pgbouncer", port=6432)
    assert args["ssl"].check_hostname and args["ssl"].verify_mode == ssl.CERT_REQUIRED
    cfg.db_tls_ca_b64 = "invalid"
    with pytest.raises(ValueError, match="DB_TLS_CA_B64"):
        request_connection(cfg, PROFILE)


@pytest.mark.parametrize(
    "bad",
    [
        {"CLUSTER_PGBOUNCER": "true"},
        {"CLUSTER_CAPACITY_PROFILE": "standard"},
        {"ISOLATED_QUEUE_PROCESS": "1"},
    ],
)
def test_invalid_profile_refused(bad):
    with pytest.raises(ValueError, match="PgBouncer"):
        request_connection(settings("primary"), PROFILE | bad)


@pytest.mark.parametrize("role", ["worker", "monitor", "migration"])
def test_non_api_never_redirects(role):
    cfg = settings("primary")
    cfg.app_process = role
    cfg.database_url = cfg.database_url.set(username="attendance_" + role)
    with pytest.raises(ValueError, match="PgBouncer"):
        request_connection(cfg, PROFILE)


def run(*args, data=None, env=None):
    result = subprocess.run(
        args, input=data, text=True, capture_output=True, timeout=40, env=env, check=False
    )
    if result.returncode:
        raise RuntimeError(f"{args[0]} {args[1]} failed")
    return result.stdout.strip()


def certificate(folder, name, san):
    key, cert = folder / (name + ".key"), folder / (name + ".crt")
    run(
        "openssl",
        "req",
        "-newkey",
        "rsa:2048",
        "-nodes",
        "-x509",
        "-days",
        "1",
        "-subj",
        "/CN=" + name,
        "-addext",
        "subjectAltName=" + san,
        "-keyout",
        str(key),
        "-out",
        str(cert),
    )
    return key.read_bytes(), cert.read_bytes()


async def exercise(port, password, cert):
    url = URL.create(
        "postgresql+asyncpg", "attendance_api", password, "127.0.0.1", port, "attendance"
    )
    ctx = ssl.create_default_context(cadata=cert.decode())
    engines = [
        create_async_engine(
            url, pool_size=4, max_overflow=0, pool_pre_ping=True, connect_args={"ssl": ctx}
        )
        for _ in range(8)
    ]
    seen = set()
    barrier = asyncio.Barrier(32)

    async def transaction(i):
        async with engines[i % 8].begin() as db:
            row = (
                await db.execute(
                    text(
                        "SELECT pg_backend_pid(), current_user, ssl, "
                        "current_setting('attendance.reader_org', true) "
                        "FROM pg_stat_ssl WHERE pid = pg_backend_pid()"
                    )
                )
            ).one()
            assert row[1] == "attendance_api" and row[2] and not row[3]
            seen.add(row[0])
            await db.execute(
                text("SELECT set_config('attendance.reader_org', :org, false)"), {"org": str(i)}
            )
            assert await db.scalar(text("SELECT current_setting('attendance.reader_org')")) == str(
                i
            )
            if i < 32:
                await barrier.wait()
            if i % 2:
                await db.rollback()

    try:
        async with asyncio.timeout(60):
            async with asyncio.TaskGroup() as group:
                for index in range(32):
                    group.create_task(transaction(index))
            assert len(seen) == 32
            async with asyncio.TaskGroup() as group:
                for index in range(32, 1032):
                    group.create_task(transaction(index))
            assert len(seen) == 32
    finally:
        for engine in engines:
            await engine.dispose()


@pytest.mark.skipif(os.getenv("RUN_CLUSTER_PGBOUNCER") != "1", reason="Opt-in disposable Docker")
def test_disposable_tls_both_roles(tmp_path):
    import yaml

    overlay = yaml.safe_load((ROOT / "docker-compose.cluster-pgbouncer.yml").read_text())
    spec = overlay["services"]["pgbouncer"]
    assert not spec.get("ports")
    password = secrets.token_hex(24)
    network = "cluster-pool-" + secrets.token_hex(10)
    with ExitStack() as stack:
        run("docker", "network", "create", network)
        stack.callback(run, "docker", "network", "rm", network)
        cid = run(
            "docker",
            "run",
            "--pull=never",
            "-d",
            "--network",
            network,
            "--network-alias",
            "postgres",
            "--tmpfs",
            "/var/lib/postgresql/data",
            "--tmpfs",
            "/tmp",
            "-e",
            "POSTGRES_PASSWORD",
            "-e",
            "POSTGRES_DB=attendance",
            "--entrypoint",
            "sh",
            "postgres:16-alpine",
            "-ec",
            "until test -e /tmp/ready; do sleep .05; done; "
            "exec docker-entrypoint.sh postgres -c ssl=on "
            "-c ssl_cert_file=/tmp/db.crt -c ssl_key_file=/tmp/db.key",
            env={**os.environ, "POSTGRES_PASSWORD": secrets.token_hex(24)},
        )
        stack.callback(run, "docker", "rm", "-fv", cid)
        address = run(
            "docker",
            "inspect",
            "-f",
            "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}",
            cid,
        )
        key, cert = certificate(tmp_path, "postgres", "DNS:postgres,IP:" + address)
        run(
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            cid,
            "sh",
            "-ec",
            "umask 077; cat >/tmp/db.key",
            data=key.decode(),
        )
        run(
            "docker",
            "exec",
            "-i",
            "-u",
            "postgres",
            cid,
            "sh",
            "-ec",
            "umask 077; cat >/tmp/db.crt; touch /tmp/ready",
            data=cert.decode(),
        )
        for _ in range(120):
            try:
                run("docker", "exec", cid, "pg_isready", "-U", "postgres", "-h", "127.0.0.1")
                break
            except RuntimeError:
                time.sleep(0.5)
        run(
            "docker",
            "exec",
            "-i",
            cid,
            "psql",
            "-U",
            "postgres",
            "-d",
            "attendance",
            "-v",
            "ON_ERROR_STOP=1",
            data=f"CREATE ROLE attendance_api LOGIN PASSWORD '{password}';",
        )
        for node in ("primary", "secondary"):
            tls_key, tls_cert = certificate(tmp_path, "pgbouncer", "DNS:pgbouncer,IP:127.0.0.1")
            env = {
                "CLUSTER_CAPACITY_PROFILE": "32cpu128gb",
                "CLUSTER_NODE": node,
                "PRIMARY_BIND_IP": address,
                "ATTENDANCE_API_PASSWORD": password,
                "DB_TLS_CA_B64": encode(cert + tls_cert),
                "PGBOUNCER_TLS_CERT_B64": encode(tls_cert),
                "PGBOUNCER_TLS_KEY_B64": encode(tls_key),
            }
            assert set(env) == set(spec["environment"])
            shell = ROOT / "docker/cluster-pgbouncer.sh"
            proxy = run(
                "docker",
                "run",
                "--pull=never",
                "-d",
                "--network",
                network,
                "--network-alias",
                "pgbouncer",
                "--read-only",
                "--cap-drop",
                "ALL",
                "--tmpfs",
                spec["tmpfs"][0],
                "-v",
                f"{shell}:/opt/cluster-pgbouncer.sh:ro",
                "-p",
                "127.0.0.1::6432",
                *(arg for k in env for arg in ("-e", k)),
                "--entrypoint",
                "sh",
                spec["image"],
                "/opt/cluster-pgbouncer.sh",
                "start",
                env={**os.environ, **env},
            )
            with ExitStack() as proxy_stack:
                proxy_stack.callback(run, "docker", "rm", "-fv", proxy)
                for _ in range(15):
                    try:
                        run("docker", "exec", proxy, *spec["healthcheck"]["test"][1:])
                        break
                    except RuntimeError:
                        time.sleep(0.25)
                else:
                    pytest.fail(f"{node} pool did not pass verified TLS health")
                port = int(run("docker", "port", proxy, "6432/tcp").split(":")[1])
                asyncio.run(exercise(port, password, tls_cert))
