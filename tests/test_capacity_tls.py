"""Opt-in smoke test for the loopback TLS distributor. No database required."""

import asyncio
import shutil
import ssl
from contextlib import AsyncExitStack

import pytest

from tests.capacity_tls import balancer


@pytest.mark.skipif(
    not (shutil.which("openssl") and shutil.which("node")), reason="TLS drill tools"
)
@pytest.mark.asyncio
async def test_tls_balancer_alternates_workers(tmp_path):
    async def reply(reader, writer):
        try:
            assert await reader.readexactly(4) == b"ping"
            writer.write(str(writer.get_extra_info("sockname")[1]).encode())
            await writer.drain()
        finally:
            writer.close()

    async with AsyncExitStack() as stack:
        ports = []
        for _ in range(4):
            server = await stack.enter_async_context(
                await asyncio.start_server(reply, "127.0.0.1", 0)
            )
            ports.append(server.sockets[0].getsockname()[1])
        addresses, context = stack.enter_context(balancer(tmp_path, ports))
        assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
        for port in ports * 2:
            async with asyncio.timeout(5):
                reader, writer = await asyncio.open_connection(
                    "127.0.0.1", addresses[0], ssl=context
                )
                try:
                    writer.write(b"ping")
                    assert await reader.read() == str(port).encode()
                finally:
                    writer.close()
                    await writer.wait_closed()
