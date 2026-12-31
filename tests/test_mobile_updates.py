import pytest
from fastapi import HTTPException

from app.core.config import get_settings
from app.services.mobile_updates import evaluate, validate_policy
from tests.conftest import auth_headers
from tests.test_device_replacements import old  # noqa: F401

RULE = {
    "minimum_build": "10",
    "recommended_build": "12",
    "latest_build": "15",
    "rollout_percent": "100",
}


def test_boundaries():
    for size in [0, 5, 20, 50, 100]:
        policy = {**RULE, "rollout_percent": str(size)}
        assert (
            sum(
                evaluate(policy, bucket, 9, 9, "test")["status"] == "required"
                for bucket in range(100)
            )
            == size
        )
    for build, state in [
        (9, "required"),
        (10, "recommended"),
        (12, "optional"),
        (15, "current"),
        (16, "current"),
    ]:
        assert evaluate(RULE, 0, 999, build, "test")["status"] == state
    assert evaluate(RULE, 0, 999, None, "test")["status"] == "required"
    critical = {**RULE, "critical_build": "9", "rollout_percent": "5"}
    assert evaluate(critical, 99, 999, 8, "test")["status"] == "required"
    assert evaluate(critical, 99, 9, 9, "test")["status"] == "current"


def test_invalid_changes(monkeypatch):
    with pytest.raises(HTTPException, match="verified_apk_required"):
        validate_policy(RULE, {})
    monkeypatch.setattr(get_settings(), "apk_security_mode", "enforce")
    with pytest.raises(HTTPException, match="queue_recovery_required"):
        validate_policy(RULE, {})
    monkeypatch.setattr(get_settings(), "mobile_recovery_verified_build", 10)
    validate_policy(RULE, {})
    validate_policy({**RULE, "rollout_percent": "0"}, {})
    for key, value in [
        ("latest_build", "11"),
        ("minimum_build", "01"),
        ("recommended_build", "9"),
        ("rollout_percent", "70"),
    ]:
        with pytest.raises(HTTPException):
            validate_policy({**RULE, key: value}, {})
    with pytest.raises(HTTPException, match="critical_floor"):
        validate_policy({}, {"critical_build": "1"})


def test_restricted_session(client, old, monkeypatch):  # noqa: F811
    old.device["app_version"] = "1.0.0+999"
    phone = old.headers()
    root = auth_headers(client)
    url = "/api/v1/admin/mobile-config"

    async def verified(*args):
        pass

    monkeypatch.setattr("app.api.v1.endpoints.mobile_config.require_step_up", verified)
    monkeypatch.setattr(get_settings(), "apk_security_mode", "enforce")
    proposal = {
        "scope": "platform",
        "values": {"latest_build": "25", "critical_build": "20", "rollout_percent": "5"},
        "reason": "Test Android",
        "base": 0,
    }
    preview = client.post(url + "/preview", headers=root, json=proposal)
    assert preview.status_code == 200, preview.text
    proposal["fingerprint"] = preview.json()["fingerprint"]
    assert client.post(url + "/apply", headers=root, json=proposal).status_code == 200
    decision = client.get("/api/v1/config/mobile", headers=phone).json()["update"]
    assert decision["status"] == "required"
    assert decision["restricted_operations"] == ["check_in_session"]
    sessions = "/api/v1/attendance/sessions"
    assert client.post(sessions, json={"event_type": "check_in"}, headers=phone).status_code == 426
    assert client.post(sessions, json={"event_type": "check_out"}, headers=phone).status_code != 426
