import asyncio
import base64
import hashlib
from types import SimpleNamespace

import httpx

from app.services.play_integrity import classify, observe
from app.services.audit_service import redact


def test_binding_age_and_review():
    message = b"challenge"
    details = dict(requestPackageName="fixture", timestampMillis="1000",
                   requestHash=base64.urlsafe_b64encode(hashlib.sha256(message).digest()).decode().rstrip("="))
    payload = dict(requestDetails=details, appIntegrity=dict(packageName="fixture", appRecognitionVerdict="PLAY_RECOGNIZED"))
    assert classify(payload, "fixture", message, 1000) == "review"
    payload["deviceIntegrity"] = dict(deviceRecognitionVerdict=["MEETS_DEVICE_INTEGRITY"])
    assert classify(payload, "fixture", message, 1000) == "recognized"
    assert classify(payload, "fixture", b"other", 1000) == "mismatch"
    assert classify(payload, "fixture", message, 122000) == "mismatch"
    assert classify(payload, "other", message, 1000) == "mismatch"


def test_optional_observation(tmp_path, monkeypatch):
    path = tmp_path / "fixture"
    settings = SimpleNamespace(app_env="staging", play_integrity_access_token_file=str(path))
    assert asyncio.run(observe(settings, None, b"x")) == "missing"
    assert asyncio.run(observe(settings, "fake", b"x")) == "unavailable"
    path.write_text("synthetic")

    async def post(self, url, headers, json):
        assert ".staging:decodeIntegrityToken" in url
        assert headers["Authorization"] == "Bearer synthetic"
        assert json == {"integrity_token": "fake"}
        return httpx.Response(200, request=httpx.Request("POST", url),
                              json={"tokenPayloadExternal": {"requestDetails": {}}})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    assert asyncio.run(observe(settings, "fake", b"x")) == "mismatch"
    assert redact({"play_integrity_token": "fake"}) == {"play_integrity_token": "[REDACTED]"}


def test_registration_observes_without_blocking(client, enrolled_employee, monkeypatch):
    from cryptography.hazmat.primitives.asymmetric import ec

    from app.core.config import get_settings
    from app.services import device_proofs
    from tests.conftest import ADMIN_PASSWORD, EMPLOYEE_FIXTURE_EMAIL
    from tests.test_device_proofs import LOGIN, installation, sign

    settings = get_settings()
    monkeypatch.setattr(settings, "device_proofs_enabled", True)
    monkeypatch.setattr(settings, "device_registration_enabled", True)
    monkeypatch.setattr(settings, "play_integrity_access_token_file", "fixture")
    observed = []

    async def observe_fixture(settings, token, message):
        observed.append((token, message))
        return "review"

    monkeypatch.setattr(device_proofs, "observe", observe_fixture)
    key = ec.generate_private_key(ec.SECP256R1())
    device = installation(key)
    credentials = dict(email=EMPLOYEE_FIXTURE_EMAIL, password=ADMIN_PASSWORD, installation=device)
    challenge = client.post(LOGIN, json=credentials).json()
    assert challenge["play_integrity_requested"] is True
    device["proof"] = dict(sign(key, challenge), play_integrity_token="synthetic")
    assert "access_token" in client.post(LOGIN, json=credentials).json()
    assert observed == [("synthetic", base64.b64decode(challenge["signing_bytes"]))]
