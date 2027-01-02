"""Offline PostgreSQL capacity checks with fake connections only."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import TimeoutError as PoolTimeout
from sqlalchemy.pool import AsyncAdaptedQueuePool
from sqlalchemy.util import greenlet_spawn

from app.backups import receipts
from app.core import database
from app.core.pool_limits import api_limits, session_limits


def test_cluster_and_legacy_limits_are_finite():
    assert api_limits({}) == (
        {"pool_size": 8, "max_overflow": 0, "pool_timeout": 30},
        {"pool_size": 2, "max_overflow": 0, "pool_timeout": 5},
    )
    assert api_limits({}, cluster=False) == (
        {"pool_size": 5, "max_overflow": 10, "pool_timeout": 30},
        {"pool_size": 4, "max_overflow": 0, "pool_timeout": 5},
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("DB_POOL_SIZE", "0"),
        ("DB_POOL_SIZE", "33"),
        ("DB_POOL_SIZE", "2_0"),
        ("DB_MAX_OVERFLOW", "-1"),
        ("DB_MAX_OVERFLOW", "11"),
        ("DB_POOL_TIMEOUT_SECONDS", "0"),
        ("DB_POOL_TIMEOUT_SECONDS", "61"),
        ("DB_RECEIPT_POOL_SIZE", "0"),
        ("DB_RECEIPT_POOL_SIZE", "9"),
        ("DB_RECEIPT_POOL_SIZE", "invalid"),
    ],
)
def test_unbounded_or_malformed_settings_rejected(name, value):
    with pytest.raises(ValueError, match=name) as exc:
        api_limits({name: value})
    assert "invalid" not in str(exc.value)


def test_explicit_limits_apply_to_test_harness_but_not_dedicated_workers():
    env = {
        "DB_POOL_SIZE": "12",
        "DB_MAX_OVERFLOW": "2",
        "DB_RECEIPT_POOL_SIZE": "3",
        "DB_POOL_TIMEOUT_SECONDS": "1",
    }
    api, receipt = api_limits(env)
    assert session_limits(env, cluster=False, process=None) == api
    assert api == {"pool_size": 12, "max_overflow": 2, "pool_timeout": 1}
    assert receipt == {"pool_size": 3, "max_overflow": 0, "pool_timeout": 1}
    for role in ("worker", "monitor"):
        assert session_limits(env, cluster=True, process=role) == {
            "pool_size": 2,
            "max_overflow": 0,
            "pool_timeout": 30,
        }
    env["ISOLATED_QUEUE_PROCESS"] = "1"
    assert session_limits(env, cluster=True, process="worker") == {
        "pool_size": 1,
        "max_overflow": 0,
        "pool_timeout": 30,
    }


async def test_queue_retains_only_its_configured_connections():
    limits = session_limits({"ISOLATED_QUEUE_PROCESS": "1"}, cluster=True, process="worker")
    pool = AsyncAdaptedQueuePool(
        creator=MagicMock,
        pool_size=limits["pool_size"],
        max_overflow=limits["max_overflow"],
        timeout=0.01,
    )
    first = await greenlet_spawn(pool.connect)
    try:
        with pytest.raises(PoolTimeout):
            await greenlet_spawn(pool.connect)
        assert pool.checkedout() == 1
    finally:
        first.close()
    reused = await greenlet_spawn(pool.connect)
    reused.close()
    assert pool.checkedout() == 0
    pool.dispose()


async def test_request_timeout_closes_session_without_retry(monkeypatch):
    factory = MagicMock()
    monkeypatch.setattr(database, "AsyncSessionLocal", factory)
    provider = database.get_db()
    await anext(provider)
    with pytest.raises(HTTPException) as exc:
        await provider.athrow(PoolTimeout("private connection details"))
    assert exc.value.status_code == 503
    assert exc.value.headers == {"Retry-After": "1", "Cache-Control": "no-store"}
    assert "private" not in exc.value.detail
    factory.assert_called_once()
    factory.return_value.__aexit__.assert_awaited_once()


async def test_receipt_pool_is_separate_and_fails_closed(monkeypatch):
    config = SimpleNamespace(cluster_node="primary", database_url="unused", receipt_standby="test")
    primary = SimpleNamespace(dispose=AsyncMock())
    secondary = MagicMock()
    secondary.dispose = AsyncMock()
    secondary.connect.return_value.__aenter__.side_effect = PoolTimeout()
    create = MagicMock(return_value=secondary)
    monkeypatch.setattr(receipts, "_pool", None)
    monkeypatch.setattr(receipts, "get_settings", lambda: config)
    monkeypatch.setattr(receipts, "create_async_engine", create)
    monkeypatch.setattr(database, "engine", primary)
    monkeypatch.setenv("DB_RECEIPT_POOL_SIZE", "3")
    monkeypatch.setenv("DB_POOL_TIMEOUT_SECONDS", "12")
    assert not await receipts.confirmed(config)
    assert not await receipts.confirmed(config)
    create.assert_called_once_with(
        "unused", pool_size=3, max_overflow=0, pool_timeout=5, pool_pre_ping=True, connect_args={}
    )
    await database.close_pools()
    primary.dispose.assert_awaited_once()
    secondary.dispose.assert_awaited_once()
    assert receipts._pool is None


@pytest.mark.parametrize("workers", ["2", "8"])
def test_32cpu_cluster_two_host_api_budget(workers):
    env = {"CLUSTER_CAPACITY_PROFILE": "32cpu128gb", "API_WORKERS": workers}
    request, receipt = api_limits(env)
    assert request == {"pool_size": 4, "max_overflow": 0, "pool_timeout": 30}
    assert receipt == {"pool_size": 1, "max_overflow": 0, "pool_timeout": 5}
    assert 2 * int(workers) * (request["pool_size"] + receipt["pool_size"]) <= 80
    assert session_limits(env, cluster=True, process="api") == request
    assert session_limits(env, cluster=True, process="monitor")["pool_size"] == 2
    assert api_limits(env, cluster=False) == api_limits({}, cluster=False)


@pytest.mark.parametrize(
    "change",
    [
        {"API_WORKERS": "9"},
        {"API_WORKERS": "0"},
        {"API_WORKERS": "０"},
        {"API_WORKERS": "08"},
        {"DB_POOL_SIZE": "5"},
        {"DB_RECEIPT_POOL_SIZE": "2"},
        {"API_WORKERS": "4", "DB_POOL_SIZE": "9"},
        {"API_WORKERS": "4", "DB_RECEIPT_POOL_SIZE": "3"},
        {"API_WORKERS": "2", "DB_MAX_OVERFLOW": "1"},
        {"CLUSTER_CAPACITY_PROFILE": "incorrect"},
        {"CLUSTER_CAPACITY_PROFILE": "standard"},
    ],
)
def test_32cpu_rejects_invalid_workers_and_pool_budgets(change):
    env = {"CLUSTER_CAPACITY_PROFILE": "32cpu128gb", "API_WORKERS": "8", **change}
    with pytest.raises(ValueError):
        session_limits(env, cluster=True, process="api")


def test_standard_budget_counts_overflow_and_receipts():
    env = {"API_WORKERS": "4", "DB_POOL_SIZE": "5", "DB_MAX_OVERFLOW": "1"}
    assert api_limits(env)[1]["pool_size"] == 2
    with pytest.raises(ValueError, match="budget"):
        api_limits({**env, "DB_MAX_OVERFLOW": "2"})


def test_pgbouncer_only_allowed_on_large_cluster_and_never_increases_pool_budget():
    profile = {"CLUSTER_CAPACITY_PROFILE": "32cpu128gb"}
    enabled = {**profile, "CLUSTER_PGBOUNCER": "1"}
    assert api_limits(profile) == api_limits(enabled)
    with pytest.raises(ValueError, match="budget"):
        api_limits({**enabled, "DB_POOL_SIZE": "5"})
    with pytest.raises(ValueError, match="CLUSTER_PGBOUNCER"):
        api_limits({"CLUSTER_PGBOUNCER": "1"})
    with pytest.raises(ValueError, match="CLUSTER_PGBOUNCER"):
        api_limits({**profile, "CLUSTER_PGBOUNCER": "yes"})


@pytest.mark.asyncio
async def test_32cpu_receipt_uses_one_connection_and_checks_replay(monkeypatch):
    config = SimpleNamespace(cluster_node="primary", database_url="unused", receipt_standby="test")
    monkeypatch.setattr(receipts, "get_settings", lambda: config)
    monkeypatch.setattr(receipts, "_pool", None)
    pool = MagicMock()
    create = MagicMock(return_value=pool)
    monkeypatch.setattr(receipts, "create_async_engine", create)
    replay = AsyncMock()
    monkeypatch.setattr(receipts, "wait_replay", replay)
    for key, value in {
        "CLUSTER_CAPACITY_PROFILE": "32cpu128gb",
        "API_WORKERS": "8",
        "DB_POOL_SIZE": "4",
        "DB_MAX_OVERFLOW": "0",
        "DB_RECEIPT_POOL_SIZE": "1",
        "DB_POOL_TIMEOUT_SECONDS": "30",
    }.items():
        monkeypatch.setenv(key, value)
    assert await receipts.confirmed(config)
    create.assert_called_once_with(
        "unused", pool_size=1, max_overflow=0, pool_timeout=5, pool_pre_ping=True, connect_args={}
    )
    replay.assert_awaited_once_with(pool.connect.return_value.__aenter__.return_value, "test")
    replay.side_effect = TimeoutError()
    assert not await receipts.confirmed(config)
