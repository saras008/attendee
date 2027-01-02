"""Local HAProxy TLS termination against disposable loopback Uvicorn workers only."""

import csv
import http.client
import socket
import subprocess
import time
from contextlib import contextmanager

from tests.capacity_tls import certificate


def wait_members(proxy_state, expected):
    process, stats_port, members = proxy_state
    start = time.monotonic()
    while time.monotonic() - start < 30:
        if process.poll() is not None:
            raise RuntimeError("Local HAProxy stopped")
        client = http.client.HTTPConnection("127.0.0.1", stats_port, timeout=2)
        try:
            client.request("GET", "/stats;csv")
            rows = csv.DictReader(client.getresponse().read().decode().splitlines())
            actual = {r["svname"]: r["status"] for r in rows if r["svname"] in members}
            if actual == {name: "UP" if name in expected else "DOWN" for name in members}:
                return round((time.monotonic() - start) * 1000)
        except (OSError, http.client.HTTPException):
            pass
        finally:
            client.close()
        time.sleep(0.2)
    raise RuntimeError("Expected HAProxy members did not converge")


@contextmanager
def proxy(directory, ports):
    key, cert, context = certificate(directory)
    pem = directory / "capacity.pem"
    pem.touch(mode=0o600)
    pem.write_bytes(cert.read_bytes() + key.read_bytes())
    with socket.socket() as frontend, socket.socket() as stats:
        frontend.bind(("127.0.0.1", 0))
        stats.bind(("127.0.0.1", 0))
        port = frontend.getsockname()[1]
        stats_port = stats.getsockname()[1]
    cfg = f"""global
  maxconn 4096
  nbthread 1
defaults
  timeout connect 5s
  timeout client 95s
  timeout server 95s
  timeout check 3s
  retries 0
listen metrics
  bind 127.0.0.1:{stats_port}
  mode http
  stats enable
  stats uri /stats
listen api
  bind 127.0.0.1:{port} ssl crt capacity.pem ssl-min-ver TLSv1.2
  mode http
  option http-keep-alive
  option prefer-last-server
  http-reuse never
  timeout http-request 60s
  balance roundrobin
  retries 1
  retry-on conn-failure
  option redispatch
  option httpchk GET /health/live
  http-check expect status 200
  default-server check inter 1s rise 2 fall 2 init-state fully-down
"""
    members = {f"worker{i}" for i in range(len(ports))}
    for i, worker in enumerate(ports):
        cfg += f"  server worker{i} 127.0.0.1:{worker}\n"
    config = directory / "capacity.cfg"
    config.write_text(cfg)
    with subprocess.Popen(["haproxy", "-db", "-f", config.name], cwd=directory) as process:
        try:
            state = (process, stats_port, members)
            wait_members(state, members)
            yield [port], context, state
        finally:
            process.terminate()
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
