"""Synthetic configuration only. No live application or Redis connection."""

import base64
import secrets
import ssl
from types import SimpleNamespace

import pytest
from redis.asyncio.connection import SSLConnection

from app.core import rate_limit
from app.core.production import credentials


def fixture_settings(node="primary"):
    ca = ssl.create_default_context().get_ca_certs(binary_form=True)[0]
    db = secrets.token_hex(24)
    return SimpleNamespace(
        cluster_node=node,
        app_process="api",
        database_url=f"postgresql+asyncpg://attendance_api:{db}@10.1.2.3:5432/attendance",
        db_tls_ca_b64=base64.b64encode(ssl.DER_cert_to_PEM_cert(ca).encode()).decode(),
        redis_url=f"rediss://:{secrets.token_hex(24)}@redis:6379/0",
        _is_placeholder=lambda _: False,
    )


@pytest.mark.parametrize(("node", "host"), [("primary", "redis"), ("secondary", "10.1.2.3")])
def test_verified_tls_pool(node, host, monkeypatch):
    config = fixture_settings(node)
    config.redis_url = config.redis_url.replace("@redis:", f"@{host}:")
    credentials(config)
    monkeypatch.setattr(rate_limit, "_POOL", None)
    monkeypatch.setattr(rate_limit, "get_settings", lambda: config)
    pool = rate_limit.get_rate_limit_pool()
    assert pool.connection_class is SSLConnection
    args = pool.connection_kwargs
    assert args["host"] == host
    assert args["ssl_check_hostname"] and args["ssl_cert_reqs"] == "required"
    assert args["ssl_ca_data"].encode() == base64.b64decode(config.db_tls_ca_b64)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("rediss:", "redis:"),
        ("@redis:", "@localhost:"),
        ("/0", "/1"),
        ("/0", "/0?ssl_cert_reqs=none"),
    ],
)
def test_cluster_rejects_cache_overrides(key, value):
    config = fixture_settings()
    config.redis_url = config.redis_url.replace(key, value)
    with pytest.raises(ValueError, match="REDIS_URL"):
        credentials(config)


def test_cluster_rejects_invalid_ca_and_secondary_local_cache():
    config = fixture_settings("secondary")
    with pytest.raises(ValueError, match="REDIS_URL"):
        credentials(config)
    config.redis_url = config.redis_url.replace("@redis:", "@10.1.2.3:")
    config.db_tls_ca_b64 = "invalid"
    with pytest.raises(ValueError, match="DB_TLS_CA_B64"):
        credentials(config)


@pytest.mark.asyncio
async def test_share_only_pending_read_and_survive_cancellation(monkeypatch):
    import asyncio
    from unittest.mock import AsyncMock

    from app.core import cluster_maintenance as mirror

    cache = AsyncMock()
    cache.__aenter__.return_value = cache
    ready = asyncio.Event()
    release = asyncio.Event()

    async def read(key):
        assert key == mirror.KEY
        ready.set()
        await release.wait()
        return b"response"

    cache.get.side_effect = read
    monkeypatch.setattr(mirror, "Redis", lambda **kwargs: cache)
    monkeypatch.setattr(mirror, "get_maintenance_pool", lambda: None)
    callers = [asyncio.create_task(mirror._heartbeat()) for _ in range(1000)]
    await asyncio.wait_for(ready.wait(), 2)
    callers[0].cancel()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await callers[0]
    assert await asyncio.gather(*callers[1:]) == [b"response"] * 999
    assert cache.get.await_count == 1
    assert not mirror._pending
    await mirror._heartbeat()
    assert cache.get.await_count == 2


@pytest.mark.asyncio
async def test_heartbeat_capacity_independent_of_limiter(monkeypatch):
    config = fixture_settings()
    monkeypatch.setattr(rate_limit, "get_settings", lambda: config)
    monkeypatch.setattr(rate_limit, "_POOL", None)
    monkeypatch.setattr(rate_limit, "_MAINTENANCE_POOL", None)
    main = rate_limit.get_rate_limit_pool()
    heartbeat = rate_limit.get_maintenance_pool()
    assert main is not heartbeat
    assert main.max_connections == 20
    assert main.timeout == heartbeat.timeout == 1
    assert heartbeat.max_connections == 2
    assert heartbeat.connection_kwargs["ssl_check_hostname"]
    await rate_limit.close_rate_limit_pool()
    assert rate_limit._POOL is rate_limit._MAINTENANCE_POOL is None


@pytest.mark.asyncio
async def test_disposable_limiter_burst(monkeypatch):
    import asyncio
    import os
    from collections import Counter

    from fastapi import HTTPException
    from redis.asyncio import Redis

    if os.getenv("OUTAGE_DRILL") != "1" or not os.getenv("FIXTURE_DB_MARKER"):
        pytest.skip("Run scripts/test-isolated.sh --redis-burst")
    settings = rate_limit.get_settings()
    assert settings.app_env == "test" and settings.redis_url.startswith("redis://127.0.0.1:")
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(rate_limit, "_POOL", None)
    monkeypatch.setattr(rate_limit, "_MAINTENANCE_POOL", None)
    key = "ratelimit:synthetic:" + secrets.token_hex(12)

    async def attempt():
        try:
            await rate_limit.enforce_rate_limit(key, 700, 60, fail_closed=True)
        except HTTPException as exc:
            return exc.status_code
        return 200

    async def probe():
        async with Redis(connection_pool=rate_limit.get_maintenance_pool()) as cache:
            assert await cache.ping()

    try:
        results, _ = await asyncio.gather(
            asyncio.gather(*(attempt() for _ in range(1000))), probe()
        )
        print("REDIS_BURST", dict(Counter(results)))
        assert Counter(results) == {200: 700, 429: 300}
        async with Redis(connection_pool=rate_limit.get_rate_limit_pool()) as client:
            assert await client.get(key) == b"1000"
            assert 0 < await client.ttl(key) <= 60
    finally:
        await rate_limit.close_rate_limit_pool()
