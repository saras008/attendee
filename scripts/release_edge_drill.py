"""Run the deployed Nginx rules and rate limiter on ephemeral loopback ports only."""

import asyncio
import http.client
import ssl
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


def docker(*args):
    return subprocess.check_output(["docker", *args], text=True).strip()


@contextmanager
def temporary(*args):
    cid = docker("run", "--pull=never", "--rm", "-d", *args)
    try:
        yield cid
    finally:
        docker("stop", "-t", "2", cid)


def port(cid, internal):
    host, value = docker("port", cid, f"{internal}/tcp").split(":")
    if host != "127.0.0.1":
        raise RuntimeError("Expected loopback-only port")
    return int(value)


def check(condition, msg):
    if not condition:
        raise RuntimeError(msg)


def read_local_login(connection):
    # The generated CA can become visible before Nginx accepts local traffic.
    # Only retry startup disconnects. Never ignore certificate or response errors.
    deadline = time.monotonic() + 10
    while True:
        try:
            connection.request("GET", "/login", headers={"Host": "localhost"})
            return connection.getresponse()
        except (ConnectionRefusedError, ConnectionResetError):
            connection.close()
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)


def edge():
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subprocess.run([
            "openssl", "req", "-x509", "-nodes", "-newkey", "rsa:2048",
            "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost",
            "-days", "1", "-keyout", str(folder / "privkey.pem"),
            "-out", str(folder / "fullchain.pem"),
        ], check=True, stderr=subprocess.PIPE)
        cert = (folder / "fullchain.pem").read_text()
        for name in ("hosts.envsh", "common.inc", "start.sh", "production.template"):
            rules = Path("docker/nginx", name).read_text()
            (folder / name).write_text(rules.replace("proxy_pass http://$web;", 'return 200 "synthetic";'))
        with temporary(
            "-p", "127.0.0.1::443", "-p", "127.0.0.1::80",
            "-e", "APP_URL=https://localhost",
            "-v", f"{folder}:/etc/attendance:ro",
            "-v", f"{folder}:/etc/letsencrypt/live/localhost:ro",
            "nginx:1.30-alpine", "sh", "/etc/attendance/start.sh",
        ) as cid:
            plain = http.client.HTTPConnection("127.0.0.1", port(cid, 80), timeout=5)
            redirect = read_local_login(plain)
            check(
                redirect.status in (301, 308)
                and redirect.getheader("location") == "https://localhost/login",
                "HTTPS redirect",
            )
            plain.close()
            tls = http.client.HTTPSConnection(
                "localhost",
                port(cid, 443),
                context=ssl.create_default_context(cadata=cert),
                timeout=5,
            )
            response = read_local_login(tls)
            check(response.status == 200 and response.read() == b"synthetic", "Unexpected route")
            for key, value in {
                "Strict-Transport-Security": "max-age=31536000",
                "X-Content-Type-Options": "nosniff",
                "X-Frame-Options": "DENY",
                "Referrer-Policy": "strict-origin-when-cross-origin",
                "Permissions-Policy": "microphone=()",
            }.items():
                check(value in response.getheader(key, ""), key)
            tls.close()
            print("Local Nginx: redirect, trusted localhost certificate and five headers passed")


async def rate():
    from fastapi import HTTPException

    from app.core import rate_limit

    async def call(expected):
        try:
            await rate_limit.enforce_rate_limit("synthetic", 2, 30, fail_closed=True)
        except HTTPException as exc:
            check(exc.status_code == expected, "Unexpected rate response")
        else:
            check(expected == 200, "Request should have been blocked")

    with temporary("-p", "127.0.0.1::6379", "redis:7.4-alpine") as cid:
        cfg = SimpleNamespace(
            rate_limit_enabled=True, redis_url=f"redis://127.0.0.1:{port(cid, 6379)}/0"
        )
        with patch.object(rate_limit, "get_settings", return_value=cfg):
            try:
                for _ in range(30):
                    if (
                        docker("exec", cid, "sh", "-c", "redis-cli ping 2>/dev/null || true")
                        == "PONG"
                    ):
                        break
                    await asyncio.sleep(0.1)
                await call(200)
                await call(200)
                await call(429)
                check(
                    0 < int(docker("exec", cid, "redis-cli", "ttl", "synthetic")) <= 30,
                    "Missing TTL",
                )
                await rate_limit.close_rate_limit_pool()
                with patch.object(
                    rate_limit,
                    "get_settings",
                    return_value=SimpleNamespace(
                        rate_limit_enabled=True, redis_url="redis://127.0.0.1:1/0"
                    ),
                ):
                    await call(503)
                await rate_limit.close_rate_limit_pool()
                docker("exec", cid, "redis-cli", "del", "synthetic")
                await call(200)
            finally:
                await rate_limit.close_rate_limit_pool()
    print("Local Redis: allowed, limited, expiry, dependency failure and recovery passed")


if __name__ == "__main__":
    edge()
    asyncio.run(rate())
