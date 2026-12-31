"""Reject ambiguous targets before connecting and attest the same transaction before DDL."""
import re

from sqlalchemy import text


class UnsafeFixtureTarget(RuntimeError):
    def __init__(self):
        super().__init__("Database fixture refused. Use a newly provisioned disposable test database.")


def check_target(environment, url, marker):
    if environment != "test" or not re.fullmatch("[a-f0-9]{32}", marker or ""):
        raise UnsafeFixtureTarget()
    if not (
        url.drivername == "postgresql+asyncpg"
        and url.host in {"localhost", "127.0.0.1", "::1"}
        and url.port and url.port != 5432 and not url.query
        and url.database == "attendance_test"
    ):
        raise UnsafeFixtureTarget()


async def attest(connection, marker):
    identity = await connection.execute(text(
        "SELECT current_database(), shobj_description(oid, 'pg_database') "
        "FROM pg_database WHERE datname = current_database()"
    ))
    if identity.one_or_none() != ("attendance_test", "disposable:" + marker):
        raise UnsafeFixtureTarget()
