"""Optional idle-aware checkout probe for the asyncpg HTTP request pool."""

from time import monotonic

from sqlalchemy import event
from sqlalchemy.engine import Dialect
from sqlalchemy.exc import DisconnectionError
from sqlalchemy.pool import Pool

_RETURNED = "attendance_pool_returned_at"


def install_idle_ping(pool: Pool, dialect: Dialect, idle_ms: int) -> None:
    """Probe idle sockets. Never retry an application transaction.

    SQLAlchemy's standard pool_pre_ping remains the default. Its asyncpg
    implementation begins and rolls back a separate transaction for each
    probe. A just-returned socket has already undergone the normal pool
    reset. Optionally skip that extra transaction during a short burst.
    """
    if dialect.name != "postgresql" or dialect.driver != "asyncpg" or not 1 <= idle_ms <= 1000:
        raise ValueError("Idle probing requires PostgreSQL asyncpg and a bounded interval")

    @event.listens_for(pool, "checkin")
    def checkin(dbapi, record):
        if dbapi is not None:
            record.info[_RETURNED] = monotonic()

    @event.listens_for(pool, "checkout")
    def checkout(dbapi, record, proxy):
        # This local check is required even when the socket has just returned.
        if record.driver_connection.is_closed():
            raise DisconnectionError("PostgreSQL socket already closed")

        # ConnectionRecord.info is cleared when a connection is replaced.
        # Fresh connections have already performed their startup handshake.
        returned = record.info.pop(_RETURNED, None)
        if returned is None or monotonic() - returned < idle_ms / 1000:
            return
        try:
            if dialect.do_ping(dbapi):
                return
        except dialect.loaded_dbapi.Error as error:
            if not dialect.is_disconnect(error, dbapi, None):
                raise
        # The pool may replace this socket before lending it to the caller.
        raise DisconnectionError("PostgreSQL socket failed its idle probe")
