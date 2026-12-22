import base64
import uuid

import pytest

from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.services.storage_profile_service import decrypt_credentials, encrypt_credentials
from tests.conftest import auth_headers, secondary_headers

TEST_STORAGE_KEY = base64.b64encode(bytes(range(32))).decode()
STORAGE_URL = "/api/v1/admin/storage-settings"


@pytest.fixture
def storage_secret(monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_secret_key", TEST_STORAGE_KEY)


def test_s3_credentials_are_encrypted_and_bound_to_their_profile(storage_secret):
    profile_id = uuid.uuid4()
    ciphertext, nonce = encrypt_credentials(profile_id, "AKIA-TEST", "secret-value")

    assert b"secret-value" not in ciphertext
    assert decrypt_credentials(profile_id, ciphertext, nonce) == ("AKIA-TEST", "secret-value")
    with pytest.raises(ValidationError):
        decrypt_credentials(uuid.uuid4(), ciphertext, nonce)


def test_saving_s3_credentials_fails_closed_without_storage_secret_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "storage_secret_key", None)
    with pytest.raises(ValidationError):
        encrypt_credentials(uuid.uuid4(), "AKIA-TEST", "secret-value")


def test_storage_settings_are_restricted_to_super_admin(client, seed):
    headers = secondary_headers(client, seed, email="hr.storage@example.com", roles=["hr_admin"])

    assert client.get(STORAGE_URL, headers=headers).status_code == 403
    assert client.put(STORAGE_URL, headers=headers, json={"backend": "local"}).status_code == 403
    assert client.post(f"{STORAGE_URL}/test", headers=headers).status_code == 403


def test_s3_profile_never_returns_secrets_and_keeps_saved_secret_on_resave(client, seed, storage_secret):
    headers = auth_headers(client)
    payload = {
        "backend": "s3",
        "label": "Cloudflare R2",
        "bucket": "evidence",
        "endpoint_url": "https://account.r2.cloudflarestorage.com",
        "region": "auto",
        "access_key_id": "AKIA-TEST",
        "secret_access_key": "super-secret-value",
    }
    saved = client.put(STORAGE_URL, headers=headers, json=payload)
    assert saved.status_code == 200, saved.text
    assert "super-secret-value" not in saved.text
    assert "AKIA-TEST" not in saved.text
    assert saved.json()["active"]["has_credentials"] is True

    resaved = client.put(
        STORAGE_URL,
        headers=headers,
        json={"backend": "s3", "bucket": "evidence-two", "endpoint_url": "https://other.example.com"},
    )
    assert resaved.status_code == 200, resaved.text
    body = resaved.json()
    assert body["active"]["bucket"] == "evidence-two"
    assert body["active"]["has_credentials"] is True
    assert sum(1 for item in body["history"] if item["is_active"]) == 1
    assert len(body["history"]) == 2


def test_s3_profile_requires_credentials_when_none_are_saved(client, seed, storage_secret):
    headers = auth_headers(client)
    response = client.put(
        STORAGE_URL, headers=headers, json={"backend": "s3", "bucket": "evidence"}
    )
    assert response.status_code == 422


def test_connection_check_writes_reads_and_removes_a_local_object(client, seed, tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "attendance_evidence_local_dir", str(tmp_path))
    headers = auth_headers(client)
    assert client.put(STORAGE_URL, headers=headers, json={"backend": "local"}).status_code == 200

    response = client.post(f"{STORAGE_URL}/test", headers=headers)

    assert response.status_code == 200, response.text
    assert response.json()["ok"] is True
    assert not any(tmp_path.rglob("*.txt"))
