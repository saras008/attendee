"""Use real SQLAlchemy checkout/reset hooks with offline fake driver sockets."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from sqlalchemy.pool import QueuePool

from app.core import pool_ping
from app.core.pool_limits import api_limits, ping_idle_ms


@pytest.mark.parametrize("bad", ["-1", "1001", "1.0", "1_0", " ", "", "５"])
def test_idle_ping_rejects_invalid_offline_preflight(bad):
    with pytest.raises(ValueError, match="DB_POOL_PING_IDLE_MS"):
        api_limits({"DB_POOL_PING_IDLE_MS": bad})


def test_standard_pre_ping_remains_default():
    assert ping_idle_ms({}) == 0
    assert ping_idle_ms({"DB_POOL_PING_IDLE_MS": "500"}) == 500
    assert ping_idle_ms({"DB_POOL_PING_IDLE_MS": "1000"}) == 1000


@pytest.fixture
def sockets(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(pool_ping, "monotonic", lambda: now[0])
    first, second = MagicMock(), MagicMock()
    first.is_closed.return_value = second.is_closed.return_value = False
    pool = QueuePool(creator=MagicMock(side_effect=[first, second]), pool_size=1, max_overflow=0)
    dialect = SimpleNamespace(
        name="postgresql",
        driver="asyncpg",
        loaded_dbapi=SimpleNamespace(Error=OSError),
        is_disconnect=MagicMock(return_value=True),
        do_ping=MagicMock(return_value=True),
    )
    pool_ping.install_idle_ping(pool, dialect, 500)
    try:
        yield pool, dialect, first, second, now
    finally:
        pool.dispose()


def test_burst_skips_network_probe_but_retains_reset_and_local_checks(sockets):
    pool, dialect, first, _, now = sockets
    for i in range(1000):
        now[0] = i / 100
        loan = pool.connect()
        assert loan.dbapi_connection is first
        loan.close()
    assert pool.checkedout() == 0
    assert first.rollback.call_count == first.is_closed.call_count == 1000
    dialect.do_ping.assert_not_called()
    now[0] += 0.5
    pool.connect().close()
    dialect.do_ping.assert_called_once_with(first)


def test_immediate_closed_socket_replaced_before_checkout(sockets):
    pool, dialect, first, second, _ = sockets
    pool.connect().close()
    first.is_closed.return_value = True
    loan = pool.connect()
    assert loan.dbapi_connection is second
    loan.close()
    dialect.do_ping.assert_not_called()


@pytest.mark.parametrize("exception", [False, True])
def test_idle_disconnect_replaced_without_replaying_transactions(sockets, exception):
    pool, dialect, first, second, now = sockets
    pool.connect().close()
    now[0] = 2.0
    if exception:
        dialect.do_ping.side_effect = OSError("Disconnected")
    else:
        dialect.do_ping.return_value = False
    loan = pool.connect()
    assert loan.dbapi_connection is second
    loan.close()
    dialect.do_ping.assert_called_once_with(first)
    first.execute.assert_not_called()
    second.execute.assert_not_called()


def test_probe_preserves_non_disconnect_failures(sockets):
    pool, dialect, _, second, now = sockets
    pool.connect().close()
    now[0] = 1.0
    dialect.do_ping.side_effect = OSError("Other server failure")
    dialect.is_disconnect.return_value = False
    with pytest.raises(OSError, match="Other server failure"):
        pool.connect()
    assert pool.checkedout() == 0
    second.is_closed.assert_not_called()


def test_refuse_unsupported_dialect():
    with pytest.raises(ValueError):
        pool_ping.install_idle_ping(QueuePool(MagicMock), SimpleNamespace(name="sqlite"), 500)
