import asyncio
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.engine import make_url

from tests.disposable import UnsafeFixtureTarget, attest, check_target

MARKER = "a" * 32
TARGET = make_url("postgresql+asyncpg://fixture@127.0.0.1:15432/attendance_test")


@pytest.mark.parametrize("env,url,marker", [
    ("development", TARGET, MARKER), ("production", TARGET, MARKER), ("staging", TARGET, MARKER),
    ("test", TARGET, ""), ("test", TARGET.set(database="attendance"), MARKER),
    ("test", TARGET.set(host="db.example.invalid"), MARKER), ("test", TARGET.set(port=5432), MARKER),
    ("test", TARGET.set(query={"host": "db.example.invalid"}), MARKER),
])
def test_unsafe_target_rejected_without_credentials(env, url, marker):
    with pytest.raises(UnsafeFixtureTarget) as err:
        check_target(env, url.set(password="synthetic-private-value"), marker)
    assert "synthetic-private-value" not in str(err.value)


@pytest.mark.parametrize("row", [None, ("attendance_test", None), ("attendance_test", "disposable:old"),
                                 ("other", "disposable:" + MARKER)])
def test_wrong_server_identity_stops_before_ddl(row):
    check_target("test", TARGET, MARKER)
    connection = AsyncMock()
    connection.execute.return_value = Mock(one_or_none=lambda: row)
    with pytest.raises(UnsafeFixtureTarget):
        asyncio.run(attest(connection, MARKER))
    assert connection.execute.await_count == 1
    assert str(connection.execute.await_args.args[0]).startswith("SELECT ")
