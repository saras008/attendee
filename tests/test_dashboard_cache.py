"""Aggregate cache tests. No application database or Redis credentials required."""

import asyncio
from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from redis.exceptions import RedisError

from app.permissions.context import TenantContext
from app.phase6 import dashboard_cache as cache

DAY = date(2026, 4, 10)
ROWS = [(DAY, 1, 42, None), (DAY, 3, 7, datetime(2026, 4, 10, 4, tzinfo=UTC))]


@pytest.fixture
def cfg(monkeypatch):
    settings = SimpleNamespace(
        app_env="test", redis_url="redis://localhost", dashboard_cache_ttl_seconds=2
    )
    monkeypatch.setattr(cache, "get_settings", lambda: settings)
    return settings


@pytest.fixture
def redis(monkeypatch):
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.get.return_value = None
    monkeypatch.setattr(cache, "get_dashboard_pool", lambda: None)
    monkeypatch.setattr(cache, "Redis", lambda **kw: client)
    return client


def test_recompute_fresh_scope_before_sharing(cfg):
    org, site = uuid4(), uuid4()
    ctx = TenantContext(user=SimpleNamespace(organization_id=org), roles={"super_admin"})

    def key(tenant=None, office=None, sites=None, service=None):
        return cache.daily_key(ctx, tenant, office, sites or {site}, DAY, DAY, service)

    base = key()
    assert base and str(org) not in base and str(site) not in base
    assert (
        len({base, key(org), key(office=site), key(sites={site, uuid4()}), key(service="security")})
        == 5
    )
    ctx.user.organization_id = uuid4()
    assert key() != base
    ctx.user.organization_id = org
    ctx.roles = {"hr_admin"}
    assert key() and key() != base
    for roles in (set(), {"supervisor"}, {"super_admin", "squad_leader"}, {"employee"}):
        ctx.roles = roles
        assert key() is None
    ctx.roles = {"super_admin"}
    cfg.dashboard_cache_ttl_seconds = 0
    assert key() is None


@pytest.mark.asyncio
async def test_hit_roundtrip_and_no_ttl_extension(cfg, redis):
    load = AsyncMock(return_value=ROWS)
    assert await cache.daily_rows("key", load) == ROWS
    args, kwargs = redis.set.await_args
    assert args[0] == "key" and kwargs["nx"] and 0 < kwargs["px"] <= 1950
    redis.get.return_value = args[1]
    assert await cache.daily_rows("key", load) == ROWS
    load.assert_awaited_once()
    redis.set.assert_awaited_once()


@pytest.mark.asyncio
async def test_fallback_and_sql_errors(cfg, redis):
    load = AsyncMock(return_value=ROWS)
    assert await cache.daily_rows(None, load) == ROWS
    redis.get.assert_not_awaited()
    redis.get.return_value = b'[["invalid",9,0,null]]'
    assert await cache.daily_rows("key", load) == ROWS
    redis.get.side_effect = RedisError()
    assert await cache.daily_rows("key", load) == ROWS
    redis.get.side_effect = None
    redis.get.return_value = None
    redis.set.side_effect = TimeoutError()
    assert await cache.daily_rows("key", load) == ROWS
    assert load.await_count == 4
    load.side_effect = ValueError("SQL failed")
    with pytest.raises(ValueError, match="SQL failed"):
        await cache.daily_rows("key", load)


@pytest.mark.asyncio
async def test_slow_query_not_stored(cfg, redis, monkeypatch):
    clock = iter([1.0, 3.0])
    monkeypatch.setattr(cache, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert await cache.daily_rows("key", AsyncMock(return_value=ROWS)) == ROWS
    redis.set.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("hit", [True, False])
async def test_concurrent_identical_scopes_share_only_current_work(cfg, redis, hit):
    async def read(key):
        await asyncio.sleep(0)
        return cache._ROWS.dump_json(ROWS) if hit else None

    redis.get.side_effect = read
    load = AsyncMock(return_value=ROWS)
    results = await asyncio.gather(*(cache.daily_rows("same", load) for _ in range(8)))
    assert results == [ROWS] * 8
    assert len({id(rows) for rows in results}) == 8
    redis.get.assert_awaited_once_with("same")
    assert load.await_count == redis.set.await_count == int(not hit)
    assert not cache._IN_FLIGHT
    await cache.daily_rows("same", load)
    assert redis.get.await_count == 2


@pytest.mark.asyncio
async def test_independent_scopes_and_leader_cancellation(cfg, redis):
    ready = asyncio.Event()

    async def blocked():
        ready.set()
        await asyncio.Event().wait()

    leader = asyncio.create_task(cache.daily_rows("org-a", blocked))
    await ready.wait()
    try:
        other = AsyncMock(return_value=[])
        assert await cache.daily_rows("org-b", other) == []
        other.assert_awaited_once()
        load = AsyncMock(return_value=ROWS)
        follower = asyncio.create_task(cache.daily_rows("org-a", load))
        await asyncio.sleep(0)
    finally:
        leader.cancel()
        with pytest.raises(asyncio.CancelledError):
            await leader
    assert await follower == ROWS
    load.assert_awaited_once()
    assert not cache._IN_FLIGHT


@pytest.mark.asyncio
async def test_timeout_and_cancelled_follower_do_not_cancel_leader(cfg, redis, monkeypatch):
    ready, release = asyncio.Event(), asyncio.Event()

    async def blocked():
        ready.set()
        await release.wait()
        return ROWS

    leader = asyncio.create_task(cache.daily_rows("same", blocked))
    await ready.wait()
    try:
        follower = asyncio.create_task(cache.daily_rows("same", blocked))
        await asyncio.sleep(0)
        follower.cancel()
        with pytest.raises(asyncio.CancelledError):
            await follower
        monkeypatch.setattr(cache, "_WAIT_SECONDS", 0)
        load = AsyncMock(return_value=[])
        assert await cache.daily_rows("same", load) == []
        load.assert_awaited_once()
    finally:
        release.set()
    assert await leader == ROWS
    assert not cache._IN_FLIGHT
