import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.exceptions import ValidationError as AppValidationError
from app.services.attendance_evidence_service import _evidence_retention_days

ROOT = Path(__file__).resolve().parents[1]


def _settings(**overrides) -> Settings:
    values = {
        "_env_file": None,
        "app_env": "production",
        "rate_limit_enabled": True,
        "secret_key": "a-production-secret-with-at-least-32-bytes",
        "bootstrap_admin_password": "A-strong-production-password-2026",
        "database_url": "postgresql+asyncpg://user:password@localhost/database",
        "redis_url": "redis://localhost:6379/0",
        "biometric_enabled": True,
        "biometric_encryption_keys_json": (
            '{"v1":"AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8="}'
        ),
        "biometric_active_key_version": "v1",
        "biometric_require_onnx_models": True,
        "biometric_threshold_calibrated": True,
        "selfie_retention_policy": "approved-retention-policy",
    }
    values.update(overrides)
    return Settings(**values)


@pytest.mark.parametrize("reference", ["", "UNREVIEWED-14"])
def test_production_rejects_unapproved_biometrics(reference):
    with pytest.raises(ValidationError, match="written release approval"):
        _settings(biometric_release_ref=reference)


def test_production_settings_require_explicit_security_readiness(monkeypatch):
    monkeypatch.setattr("app.core.config.APPROVED_BIOMETRIC_RELEASES", frozenset({"TEST-14"}))
    settings = _settings(biometric_release_ref="TEST-14")
    assert settings.biometric_require_onnx_models
    assert settings.biometric_threshold_calibrated


def test_production_allows_biometrics_disabled_without_models_or_attestation():
    settings = _settings(
        biometric_enabled=False,
        biometric_require_onnx_models=False,
        biometric_threshold_calibrated=False,
        biometric_encryption_keys_json="{}",
        biometric_active_key_version="missing",
        selfie_retention_policy="not_configured",
    )
    assert not settings.biometric_enabled
    assert not settings.biometric_require_onnx_models
    assert not settings.biometric_threshold_calibrated


def test_production_biometrics_enabled_requires_validation_flags():
    with pytest.raises(ValidationError):
        _settings(biometric_enabled=True, biometric_require_onnx_models=False)


@pytest.mark.parametrize(
    "overrides",
    [
        {"secret_key": "change-me"},
        {"bootstrap_admin_password": "ChangeThis-Immediately-123!"},
        {"biometric_require_onnx_models": False},
        {"biometric_threshold_calibrated": False},
        {"selfie_retention_policy": "not_configured"},
        {"biometric_active_key_version": "missing"},
        {
            "attendance_evidence_enabled": True,
            "attendance_evidence_storage_backend": "s3",
        },
        {
            "attendance_evidence_enabled": True,
            "attendance_evidence_storage_backend": "s3",
            "attendance_evidence_s3_bucket": "evidence-prod",
            "attendance_evidence_s3_region": "ap-southeast-1",
            "attendance_evidence_s3_endpoint_url": "http://s3.internal:9000",
            "attendance_evidence_s3_access_key_id": "AKIAEXAMPLE0123456789",
            "attendance_evidence_s3_secret_access_key": "externally-provisioned-secret-value",
        },
    ],
)
def test_production_settings_reject_incomplete_security_configuration(overrides, monkeypatch):
    monkeypatch.setattr("app.core.config.APPROVED_BIOMETRIC_RELEASES", frozenset({"TEST-14"}))
    with pytest.raises(ValidationError):
        _settings(biometric_release_ref="TEST-14", **overrides)


def test_development_settings_allow_uncalibrated_biometrics():
    settings = _settings(
        app_env="development",
        biometric_threshold_calibrated=False,
        selfie_retention_policy="not_configured",
    )
    assert not settings.biometric_threshold_calibrated


def test_seaweedfs_config_is_generated_with_private_permissions(tmp_path):
    output = tmp_path / "s3.json"
    env = {
        **os.environ,
        "S3_ACCESS_KEY_ID": "a" * 24,
        "S3_SECRET_ACCESS_KEY": "b" * 48,
        "S3_CONFIG_OUTPUT": str(output),
    }
    result = subprocess.run(
        [sys.executable, str(ROOT / "docker/seaweedfs/render_s3_config.py")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert output.stat().st_mode & 0o777 == 0o600
    config = json.loads(output.read_text(encoding="utf-8"))
    credentials = config["identities"][0]["credentials"][0]
    assert credentials == {"accessKey": "a" * 24, "secretKey": "b" * 48}


def test_seaweedfs_config_rejects_placeholder_credentials(tmp_path):
    env = {
        **os.environ,
        "S3_ACCESS_KEY_ID": "REPLACE_WITH_RANDOM_ACCESS_KEY",
        "S3_SECRET_ACCESS_KEY": "b" * 48,
        "S3_CONFIG_OUTPUT": str(tmp_path / "s3.json"),
    }
    result = subprocess.run(
        [sys.executable, str(ROOT / "docker/seaweedfs/render_s3_config.py")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "S3_ACCESS_KEY_ID" in result.stderr
    assert not (tmp_path / "s3.json").exists()


def test_seaweedfs_config_rejects_local_credentials_in_production(tmp_path):
    env = {
        **os.environ,
        "APP_ENV": "production",
        "S3_ACCESS_KEY_ID": "localdev-access-key-001",
        "S3_SECRET_ACCESS_KEY": "localdev-secret-only-not-for-production-2026",
        "S3_CONFIG_OUTPUT": str(tmp_path / "s3.json"),
    }
    result = subprocess.run(
        [sys.executable, str(ROOT / "docker/seaweedfs/render_s3_config.py")],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "externally provisioned" in result.stderr
    assert not (tmp_path / "s3.json").exists()


@pytest.mark.parametrize(
    ("configured", "configured_days", "fallback", "expected"),
    [(True, 7, 90, 7), (False, None, 90, 90), (True, 120, 90, 90)],
)
def test_evidence_retention_uses_organization_policy_when_configured(
    configured, configured_days, fallback, expected
):
    organization = SimpleNamespace(
        selfie_retention_configured=configured,
        selfie_retention_days=configured_days,
    )
    assert _evidence_retention_days(organization, fallback) == expected


def test_feature_flag_overrides_decode_redis_bytes():
    from app.core.feature_flags import _parse

    assert _parse(b"true") is True
    assert _parse(b"false") is False
    assert _parse("true") is True


def test_evidence_retention_rejects_nonpositive_policy():
    organization = SimpleNamespace(
        selfie_retention_configured=True,
        selfie_retention_days=0,
    )
    with pytest.raises(AppValidationError, match="positive selfie retention"):
        _evidence_retention_days(organization, fallback_days=30)

@pytest.mark.parametrize("origin", ["*", "http://live.test", "https://user@live.test",
                                   "https://localhost", "https://live.test/path", "https://*.test"])
def test_reject_unsafe_production_origins(origin):
    with pytest.raises(ValidationError, match="HTTPS origin"):
        _settings(biometric_enabled=False, cors_origins=origin)


def test_production_rate_limit_and_allowlist():
    with pytest.raises(ValidationError, match="rate limiting"):
        _settings(biometric_enabled=False, rate_limit_enabled=False)
    assert _settings(biometric_enabled=False).cors_origin_list == []
    origin = "https://staging.attendance.test"
    assert _settings(biometric_enabled=False, cors_origins=origin).cors_origin_list == [origin]
