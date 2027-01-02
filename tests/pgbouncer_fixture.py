"""Transaction pooling experiment restricted to the isolated launcher's fresh PostGIS."""

import asyncio
import json
import re
import secrets
import subprocess
from contextlib import ExitStack, contextmanager
from ipaddress import IPv4Address

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.disposable import UnsafeFixtureTarget, attest, check_target

IMAGE = "edoburu/pgbouncer@sha256:4a8371e79d6627e74f553d0aaa8e4c5ace20e30034fb296e569b71c89c99e108"


def docker(*args, data=None):
    run = subprocess.run(
        ["docker", *args],
        input=data,
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if run.returncode:
        raise RuntimeError(f"Disposable PgBouncer {args[0]} failed")
    return run.stdout.strip()


def validate(env, size):
    marker = env.get("FIXTURE_DB_MARKER")
    url = make_url(env["DATABASE_URL"])
    check_target(env["APP_ENV"], url, marker)
    cid = env.get("CAPACITY_CID", "")
    if not (
        re.fullmatch("[0-9a-f]{64}", cid)
        and url.username == "postgres"
        and re.fullmatch("[0-9a-f]{48}", url.password or "")
        and type(size) is int
        and 1 <= size <= 64
    ):
        raise UnsafeFixtureTarget()
    # Never join a network or write configuration before checking the container,
    # disposable marker and loopback mapping together.
    mounts = json.loads(docker("inspect", "-f", "{{json .HostConfig.Tmpfs}}", cid))
    if not mounts or "/var/lib/postgresql/data" not in mounts:
        raise UnsafeFixtureTarget()
    if docker("port", cid, "5432/tcp") != f"127.0.0.1:{url.port}":
        raise UnsafeFixtureTarget()
    stamp = docker(
        "exec",
        cid,
        "psql",
        "-XAtw",
        "-U",
        "postgres",
        "-d",
        "attendance_test",
        "-c",
        "SELECT shobj_description(oid,'pg_database') FROM pg_database WHERE datname=current_database()",
    )
    if stamp != "disposable:" + marker:
        raise UnsafeFixtureTarget()
    return cid, url, marker


async def ready(url, marker):
    engine = create_async_engine(url, connect_args={"timeout": 3})
    try:
        for attempt in range(30):
            try:
                async with engine.begin() as connection:
                    await attest(connection, marker)
                return
            except (ConnectionError, OSError):
                if attempt == 29:
                    raise
                await asyncio.sleep(0.15)
    finally:
        await engine.dispose()


@contextmanager
def proxy(env, *, size=16):
    cid, url, marker = validate(env, size)
    network = "pool-drill-" + secrets.token_hex(10)
    with ExitStack() as cleanup:
        docker("network", "create", network)
        cleanup.callback(docker, "network", "rm", network)
        docker("network", "connect", network, cid)
        cleanup.callback(docker, "network", "disconnect", network, cid)
        addresses = json.loads(docker("inspect", "-f", "{{json .NetworkSettings.Networks}}", cid))
        address = IPv4Address(addresses[network]["IPAddress"])
        config = f"""[databases]
attendance_test = host={address} port=5432 dbname=attendance_test
[pgbouncer]
listen_addr = 0.0.0.0
listen_port = 6432
unix_socket_dir =
auth_type = scram-sha-256
auth_file = /tmp/users.txt
pool_mode = transaction
default_pool_size = {size}
max_db_connections = {size}
max_client_conn = 192
max_prepared_statements = 256
server_reset_query_always = 1
server_reset_query = RESET ROLE; RESET ALL; CLOSE ALL; UNLISTEN *; SELECT pg_advisory_unlock_all(); DISCARD TEMP
query_wait_timeout = 30
log_connections = 0
log_disconnections = 0
"""
        sidecar = docker(
            "run",
            "-d",
            "--pull=never",
            "--network",
            network,
            "--read-only",
            "--tmpfs",
            "/tmp:mode=1777",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "-p",
            "127.0.0.1::6432",
            "--entrypoint",
            "/bin/sh",
            IMAGE,
            "-ec",
            "until test -e /tmp/ready; do sleep .05; done; exec /usr/bin/pgbouncer /tmp/pool.ini",
        )
        cleanup.callback(docker, "rm", "-f", sidecar)
        docker(
            "exec",
            "-i",
            sidecar,
            "sh",
            "-ec",
            'umask 077; IFS= read -r account; echo "$account" > /tmp/users.txt; cat > /tmp/pool.ini; touch /tmp/ready',
            data=f'"postgres" "{url.password}"\n' + config,
        )
        port = docker("port", sidecar, "6432/tcp")
        if not re.fullmatch(r"127\.0\.0\.1:\d+", port):
            raise UnsafeFixtureTarget()
        pooled = url.set(port=int(port.split(":")[1]))
        asyncio.run(ready(pooled, marker))
        yield pooled.render_as_string(hide_password=False)
