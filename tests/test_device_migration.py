"""Synthetic cohorts only. Use scripts/test-isolated.sh."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from tests.test_device_proofs import LOGIN, REFRESH, sign
from tests.test_device_replacements import Phone

LEGACY = "/api/v1/auth/login"
ME = "/api/v1/auth/me"


@pytest.fixture
def old(client, enrolled_employee, monkeypatch):
    for flag in (
        "device_proofs_enabled",
        "device_registration_enabled",
        "device_replacement_enabled",
    ):
        monkeypatch.setattr(get_settings(), flag, True)
    return Phone(client)


@pytest.fixture
def cohort(old, seed, enrolled_employee, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "app_env", "staging")
    offices = {}
    monkeypatch.setattr(settings, "device_migration_cohorts", {seed["org"].id: offices})
    return offices, UUID(enrolled_employee["office_id"])


def test_deadline_and_verified_rollback(client, old, cohort, monkeypatch):
    offices, office = cohort
    now = datetime.now(UTC)
    offices[office] = now - timedelta(days=14) + timedelta(minutes=1)
    data = dict(old.credentials, device_id="legacy-phone", device_platform="android")
    legacy = client.post(LEGACY, json=data).json()
    headers = {"Authorization": "Bearer " + legacy["access_token"]}
    assert client.get(ME, headers=headers).status_code == 200
    rotated = client.post(REFRESH, json={"refresh_token": legacy["refresh_token"]}).json()
    offices[office] = now - timedelta(days=14)
    assert client.get(ME, headers=headers).status_code == 401
    assert client.post(REFRESH, json={"refresh_token": rotated["refresh_token"]}).status_code == 401
    assert client.post(LEGACY, json=data).status_code == 403
    assert client.post(LEGACY, json=old.credentials).status_code == 403
    signed = old.headers()
    assert client.get(ME, headers=signed).status_code == 200
    monkeypatch.setattr(get_settings(), "device_registration_enabled", False)
    offices.clear()
    assert old.login().status_code == 200
    assert client.post(LEGACY, json=data).status_code == 403
    assert Phone(client).login("transfer").status_code == 403
    assert (
        client.post(
            "/api/v1/devices/me/lost", headers=signed, json={"reason": "Synthetic loss"}
        ).status_code
        == 200
    )
    assert client.get(ME, headers=signed).status_code == 401


def test_both_steps_require_current_cohort(client, old, cohort, seed):
    offices, office = cohort
    now = datetime.now(UTC)
    get_settings().device_migration_cohorts[seed["other"].id] = {office: now}
    offices[uuid4()] = now
    assert old.login().status_code == 403
    offices[office] = now + timedelta(days=1)
    assert old.login().status_code == 403
    offices[office] = now
    payload = dict(old.credentials, installation=old.device)
    challenge = client.post(LOGIN, json=payload).json()
    assert challenge["operation"] == "register"
    offices.clear()
    payload["installation"]["proof"] = sign(old.key, challenge)
    assert client.post(LOGIN, json=payload).status_code == 403


def test_reinstallation_and_second_phone_cannot_inherit_session(client, old, cohort):
    offices, office = cohort
    offices[office] = datetime.now(UTC)
    signed = old.headers()
    reinstall = Phone(client)
    reinstall.device["installation_id"] = old.device["installation_id"]
    assert reinstall.login().status_code == 403
    assert Phone(client).login().status_code == 403
    assert client.get(ME, headers=signed).status_code == 200
    assert client.post(LEGACY, json=old.credentials).status_code == 403


def test_upgrade_during_grace_and_lost_device(client, old, cohort, monkeypatch):
    offices, office = cohort
    offices[office] = datetime.now(UTC)
    monkeypatch.setattr(get_settings(), "web_mfa_enabled", True)
    data = dict(old.credentials, device_id="existing-phone", device_platform="android")
    original = client.post(LEGACY, json=data).json()
    rotated = client.post(
        REFRESH,
        json={
            "refresh_token": original["refresh_token"],
            "installation": old.device,
            "device_id": data["device_id"],
        },
    ).json()
    assert "access_token" in rotated and "challenge_id" not in rotated
    verified = old.login().json()
    assert client.post(LEGACY, json=data).status_code == 403
    assert client.post(REFRESH, json={"refresh_token": rotated["refresh_token"]}).status_code == 401
    assert (
        client.get(ME, headers={"Authorization": "Bearer " + rotated["access_token"]}).status_code
        == 401
    )
    replacement = Phone(client).login("lost").json()
    assert replacement["kind"] == "recovery" and "access_token" not in replacement
    assert (
        client.post(
            REFRESH, json={"refresh_token": verified["refresh_token"], "installation": old.device}
        ).status_code
        == 401
    )


@pytest.mark.parametrize("env", ["prod", "production"])
def test_production_remains_closed(old, cohort, monkeypatch, env):
    offices, office = cohort
    offices[office] = datetime.now(UTC)
    monkeypatch.setattr(get_settings(), "app_env", env)
    assert old.login().status_code == 403
    assert old.login("recovery").status_code == 403


def test_schedule_configuration():
    data = get_settings().model_dump()
    data.update(
        app_env="staging",
        device_proofs_enabled=True,
        device_migration_cohorts={uuid4(): {uuid4(): "2026-12-01T00:00:00Z"}},
    )
    assert Settings.model_validate(data).device_migration_cohorts
    with pytest.raises(ValidationError, match="require staging"):
        Settings.model_validate(dict(data, device_proofs_enabled=False))
    with pytest.raises(ValidationError, match="require staging"):
        Settings.model_validate(dict(data, app_env="production"))
    with pytest.raises(ValidationError, match="timezone"):
        Settings.model_validate(
            dict(data, device_migration_cohorts={uuid4(): {uuid4(): "2026-12-01T00:00:00"}})
        )
