from datetime import date
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest

from app.services.storage_profile_service import StorageTarget
from tests.conftest import auth_headers

URL = "/api/v1/sync/presign"
EVENT = str(uuid4())
DAY = date(2026, 12, 11)


def _payload(**overrides):
    return {
        "event_uuid": EVENT,
        "category": "attendance",
        "captured_date": DAY.isoformat(),
        "content_type": "image/jpeg",
        "byte_size": 1024,
        "sha256": "a" * 64,
        **overrides,
    }


@pytest.fixture
def s3_target(monkeypatch):
    async def _target(db):
        return StorageTarget(
            backend="s3",
            bucket="test-bucket",
            region="auto",
            endpoint_url="https://example.r2.cloudflarestorage.com",
            access_key_id="test-key",
            secret_access_key="test-secret",
        )

    monkeypatch.setattr("app.sync.api.get_active_target", _target)
    return _target


def test_presign_uses_caller_tenant_and_signed_size(client, seed, s3_target):
    employee_headers = auth_headers(client)
    response = client.post(URL, headers=employee_headers, json=_payload())
    assert response.status_code == 200, response.text
    body = response.json()
    from uuid import NAMESPACE_URL, uuid5
    reserved = str(uuid5(NAMESPACE_URL, "synthetic"))
    assert client.post(URL, headers=employee_headers, json=_payload(event_uuid=reserved)).status_code == 422
    assert body["method"] == "PUT"
    assert body["expires_in"] == 600
    assert body["object_key"] == (
        f"v2/attendance/{seed['org'].id}/2026/12/11/{EVENT}.jpg"
    )

    query = parse_qs(urlparse(body["upload_url"]).query)
    signed = query["X-Amz-SignedHeaders"][0]
    assert "content-length" in signed
    assert "content-type" in signed
    assert query["X-Amz-Expires"] == ["600"]


def test_presign_rejects_invalid_category_and_oversize(client, seed, s3_target):
    headers = auth_headers(client)
    assert client.post(URL, headers=headers, json=_payload(category="unknown")).status_code == 422
    assert client.post(
        URL, headers=headers, json=_payload(byte_size=2 * 1024 * 1024 + 1)
    ).status_code == 422
    assert client.post(URL, headers=headers, json=_payload(sha256="xyz")).status_code == 422


def test_presign_rejects_local_storage_target(client, seed, monkeypatch):
    async def _local(db):
        return StorageTarget(backend="local")

    monkeypatch.setattr("app.sync.api.get_active_target", _local)
    response = client.post(URL, headers=auth_headers(client), json=_payload())
    assert response.status_code == 422, response.text

def test_presign_uses_site_date_for_a_capture_after_local_midnight(client, seed, enrolled_employee, s3_target):
    headers = enrolled_employee["headers"]
    session = client.post("/api/v1/attendance/sessions", headers=headers, json={"event_type": "check_in"})
    assert session.status_code == 201, session.text
    payload = _payload(attendance_session_id=session.json()["id"], captured_at="2026-12-11T18:00:00Z")
    issued = client.post(URL, headers=headers, json=payload)
    assert issued.status_code == 200, issued.text
    assert issued.json()["object_key"] == f"v2/attendance/{seed['org'].id}/2026/12/12/{EVENT}.jpg"
    wrong_context = client.post(URL, headers=auth_headers(client), json=payload)
    assert wrong_context.status_code == 422
