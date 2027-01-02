"""Terminate TLS in a separate process on loopback for the isolated HTTP drill."""

import selectors
import ssl
import subprocess
from contextlib import contextmanager
from pathlib import Path


def certificate(directory):
    key = directory / "capacity.key"
    cert = directory / "capacity.crt"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        timeout=10,
        stderr=subprocess.PIPE,
    )
    context = ssl.create_default_context(cafile=str(cert))
    return key, cert, context


@contextmanager
def balancer(directory, ports):
    key, cert, context = certificate(directory)
    script = Path(__file__).with_name("capacity_lb.mjs")
    with subprocess.Popen(
        ["node", str(script), str(key), str(cert), *map(str, ports)],
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(proc.stdout, selectors.EVENT_READ)
                if not selector.select(10):
                    raise TimeoutError("Load balancer startup")
                port = int(proc.stdout.readline())
            yield [port], context
        finally:
            proc.terminate()
            try:
                proc.wait(5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
