"""Opt in to an isolated local HAProxy test with loopback HTTP backends."""

import os
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from urllib.request import HTTPSHandler, ProxyHandler, build_opener

import pytest

from tests.capacity_haproxy import proxy, wait_members


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(str(self.server.server_port).encode())

    def log_message(self, *args):
        pass


@pytest.mark.skipif(os.getenv("RUN_LOCAL_HAPROXY") != "1", reason="Local HAProxy only")
def test_tls_and_removal(tmp_path):
    with ExitStack() as stack:
        servers = []
        for _ in range(2):
            server = stack.enter_context(HTTPServer(("127.0.0.1", 0), Handler))
            Thread(target=server.serve_forever, daemon=True).start()
            stack.callback(server.shutdown)
            servers.append(server)
        ports = [s.server_port for s in servers]
        address, context, cid = stack.enter_context(proxy(tmp_path, ports))
        client = build_opener(ProxyHandler({}), HTTPSHandler(context=context))

        def read():
            with client.open(f"https://127.0.0.1:{address[0]}/", timeout=5) as response:
                return int(response.read())

        assert {read(), read()} == set(ports)
        servers[1].shutdown()
        servers[1].server_close()
        wait_members(cid, {"worker0"})
        assert read() == read() == ports[0]
