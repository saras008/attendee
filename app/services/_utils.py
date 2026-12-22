from datetime import date, datetime, time
from uuid import UUID

from sqlalchemy import inspect


def _jsonable(value):
    if isinstance(value, (UUID, datetime, date, time)):
        return str(value)
    return value


def snapshot(obj) -> dict:
    state = inspect(obj)
    return {
        key: _jsonable(getattr(obj, key))
        for key in state.mapper.column_attrs.keys()
    }


def changed_fields(before: dict, after: dict) -> dict:
    return {key: value for key, value in after.items() if before.get(key) != value}
