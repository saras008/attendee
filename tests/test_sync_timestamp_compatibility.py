import json
from datetime import timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.attendance.schemas import SyncBatchRequest, SyncItem


def test_legacy_offset_optional_but_signed_capture_requires_offset():
    event = dict(
        client_event_id=str(uuid4()), idempotency_key=str(uuid4()), event_type="check_in",
        session_id=str(uuid4()), session_token="synthetic-session-token",
        latitude=0, longitude=0, gps_accuracy_meters=10, device_timestamp="2026-05-01T10:00:00",
    )
    aware = dict(event, client_event_id=str(uuid4()), device_timestamp="2026-05-01T17:00:00+07:00")
    batch = SyncBatchRequest(batch_id=str(uuid4()), items=[event, aware])
    assert batch.items[0].device_timestamp.utcoffset() == timedelta(0)
    assert batch.items[0].device_timestamp == batch.items[1].device_timestamp
    envelope = dict(grant_id=uuid4(), signature="test", signed_capture=json.dumps(event))
    with pytest.raises(ValidationError, match="explicit time zone"):
        SyncItem(**envelope)
    assert SyncItem(**dict(envelope, signed_capture=json.dumps(aware))).device_timestamp == batch.items[0].device_timestamp
